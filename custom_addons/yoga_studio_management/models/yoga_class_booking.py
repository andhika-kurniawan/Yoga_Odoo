from datetime import timedelta
from odoo import api, fields, models, _
from odoo.exceptions import UserError


class YogaClassBooking(models.Model):
    _name = "yoga.class.booking"
    _description = "Yoga Class Booking"
    _inherit = ["mail.thread", "mail.activity.mixin"]
    _order = "session_start desc, booking_datetime asc, id asc"

    name = fields.Char(
        string="Kode Booking",
        required=True,
        copy=False,
        readonly=True,
        default=lambda self: _("New"),
        tracking=True,
    )
    session_id = fields.Many2one(
        comodel_name="yoga.class.session",
        string="Sesi Kelas",
        required=True,
        ondelete="cascade",
        tracking=True,
        index=True,
    )
    partner_id = fields.Many2one(
        comodel_name="res.partner",
        string="Member Yoga",
        required=True,
        domain="[('is_yoga_member', '=', True)]",
        tracking=True,
        index=True,
    )
    partner_phone = fields.Char(related="partner_id.phone", string="Telepon")
    partner_mobile = fields.Char(related="partner_id.mobile", string="No. WhatsApp")

    pass_id = fields.Many2one(
        comodel_name="yoga.member.pass",
        string="Paket Kuota (Pass)",
        readonly=True,
        copy=False,
        tracking=True,
    )

    class_type_id = fields.Many2one(related="session_id.class_type_id", store=True, string="Jenis Kelas")
    room_id = fields.Many2one(related="session_id.room_id", store=True, string="Ruangan")
    session_start = fields.Datetime(related="session_id.start_datetime", store=True, string="Jadwal Mulai")
    effective_instructor_id = fields.Many2one(
        related="session_id.effective_instructor_id", store=True, string="Instruktur"
    )

    booking_datetime = fields.Datetime(
        string="Waktu Booking",
        default=fields.Datetime.now,
        readonly=True,
        copy=False,
    )
    checkin_datetime = fields.Datetime(
        string="Waktu Check-in",
        readonly=True,
        copy=False,
        tracking=True,
    )

    state = fields.Selection(
        selection=[
            ("booked", "Booked"),
            ("waitlisted", "Waitlist"),
            ("attended", "Attended"),
            ("cancelled", "Cancelled (Refunded)"),
            ("late_cancelled", "Late Cancelled"),
            ("no_show", "No-Show"),
        ],
        string="Status Booking",
        default="booked",
        required=True,
        tracking=True,
        index=True,
    )

    # Medical Alerts for Front Desk Check-in Console (PRD FR-11)
    has_medical_alert = fields.Boolean(related="partner_id.yoga_has_medical_alert", string="Alert Cedera")
    medical_notes = fields.Text(related="partner_id.yoga_medical_notes", string="Catatan Medis")
    injury_low_back = fields.Boolean(related="partner_id.yoga_injury_low_back")
    injury_knee = fields.Boolean(related="partner_id.yoga_injury_knee")
    injury_wrist = fields.Boolean(related="partner_id.yoga_injury_wrist")
    pregnancy = fields.Boolean(related="partner_id.yoga_pregnancy")
    reminder_24h_sent = fields.Boolean(default=False, copy=False)
    reminder_2h_sent = fields.Boolean(default=False, copy=False)
    recognition_move_id = fields.Many2one(
        comodel_name="account.move",
        string="Jurnal Pengakuan Pendapatan",
        readonly=True,
        copy=False,
    )

    @api.model_create_multi
    def create(self, vals_list):
        for vals in vals_list:
            if vals.get("name", _("New")) == _("New"):
                vals["name"] = self.env["ir.sequence"].next_by_code("yoga.class.booking") or _("New")

            session_id = vals.get("session_id")
            partner_id = vals.get("partner_id")
            if not session_id or not partner_id:
                continue

            # Row-level locking to prevent overbooking race condition (PRD 5.4.1)
            self.env.cr.execute("SELECT id FROM yoga_class_session WHERE id = %s FOR UPDATE", [session_id])
            session = self.env["yoga.class.session"].browse(session_id)
            session.invalidate_recordset(["booked_count", "state", "booking_ids"])

            if session.state not in ("open", "full", "in_progress"):
                raise UserError(
                    _("Sesi '%s' berstatus '%s' dan tidak menerima booking baru.")
                    % (session.display_name, session.state)
                )

            existing = self.search([
                ("session_id", "=", session_id),
                ("partner_id", "=", partner_id),
                ("state", "in", ("booked", "waitlisted", "attended")),
            ], limit=1)
            if existing:
                raise UserError(
                    _("Member %s sudah terdaftar pada sesi ini dengan status %s.")
                    % (existing.partner_id.name, existing.state)
                )

            session_date = fields.Date.to_date(session.start_datetime)
            hold_waitlist = self.env["ir.config_parameter"].sudo().get_param(
                "yoga_studio_management.hold_waitlist_credit", "False"
            ) == "True"

            if session.booked_count >= session.max_capacity:
                # Kapasitas penuh -> masuk Waitlist
                if hold_waitlist:
                    pass_check = self.env["yoga.member.pass"].get_fefo_pass_for_member(
                        partner_id,
                        class_type_id=session.class_type_id.id,
                        target_date=session_date,
                    )
                    if not pass_check:
                        raise UserError(_("Member tidak memiliki paket kuota aktif yang valid untuk masuk Waitlist."))
                vals["state"] = "waitlisted"
                vals["pass_id"] = False
            else:
                # Kapasitas tersedia -> cari & kunci paket FEFO (PRD 5.4.1)
                pass_rec = self.env["yoga.member.pass"].get_fefo_pass_for_member(
                    partner_id,
                    class_type_id=session.class_type_id.id,
                    target_date=session_date,
                )
                if not pass_rec:
                    raise UserError(
                        _("Booking ditolak: Member tidak memiliki paket kuota aktif yang mencukupi, "
                          "masih berlaku pada tanggal kelas (%s), dan sesuai dengan kategori kelas '%s'.")
                        % (session_date, session.class_type_id.name)
                    )

                self.env.cr.execute("SELECT id FROM yoga_member_pass WHERE id = %s FOR UPDATE", [pass_rec.id])
                pass_rec.invalidate_recordset(["remaining_credits", "reserved_credits"])
                pass_rec.reserve_credit()
                vals["pass_id"] = pass_rec.id
                vals["state"] = "booked"

        records = super().create(vals_list)
        records.mapped("session_id")._sync_capacity_state()
        for rec in records:
            if rec.state == "booked":
                dt_local = fields.Datetime.context_timestamp(rec, rec.session_id.start_datetime)
                self.env["yoga.whatsapp.log"].send_trigger_message(
                    "WA-02",
                    rec.partner_id,
                    {
                        "class_name": rec.class_type_id.name,
                        "class_datetime": dt_local.strftime("%d %b %Y %H:%M"),
                        "instructor_name": rec.effective_instructor_id.name or "-",
                        "room_name": rec.room_id.name or "-",
                        "remaining_credits": rec.pass_id.remaining_credits if rec.pass_id else 0,
                    },
                )
        return records

    def action_checkin(self):
        """Front Desk Check-in Console action: Booked -> Attended, finalisasi kuota & cek WA-05."""
        now = fields.Datetime.now()
        for rec in self:
            if rec.state != "booked":
                raise UserError(_("Hanya booking berstatus 'Booked' yang dapat melakukan Check-in."))
            if rec.session_id.state in ("draft", "cancelled", "completed"):
                raise UserError(_("Check-in tidak diizinkan untuk sesi berstatus %s.") % rec.session_id.state)

            rec_move = False
            if rec.pass_id:
                rec_move = rec.pass_id.consume_reserved_credit(booking_ref=rec.name)
            rec.write({
                "state": "attended",
                "checkin_datetime": now,
                "recognition_move_id": rec_move.id if rec_move else False,
            })
            rec.message_post(body=_("Member melakukan Check-in dan hadir di kelas."))
            if rec.pass_id and 0 < rec.pass_id.remaining_credits <= 2:
                self.env["yoga.whatsapp.log"].send_trigger_message(
                    "WA-05",
                    rec.partner_id,
                    {
                        "remaining_credits": rec.pass_id.remaining_credits,
                        "expiry_date": rec.pass_id.expiry_date.strftime("%d %b %Y") if rec.pass_id.expiry_date else "-",
                    },
                )

    def action_cancel_booking(self):
        """
        Aturan Pembatalan (PRD 3.2.C.4 & 4.3):
        - Early Cancel (>= window jam): status Cancelled, 1 reserved credit dikembalikan.
        - Late Cancel (< window jam): status Late Cancelled, 1 credit hangus.
        - Otomatis mempromosikan urutan pertama Waitlist jika ada slot kosong.
        """
        window_str = self.env["ir.config_parameter"].sudo().get_param(
            "yoga_studio_management.cancellation_window_hours", "6.0"
        )
        try:
            window_hours = float(window_str)
        except (TypeError, ValueError):
            window_hours = 6.0

        now = fields.Datetime.now()
        for rec in self:
            if rec.state == "waitlisted":
                rec.state = "cancelled"
                rec.message_post(body=_("Antrean Waitlist dibatalkan."))
                continue

            if rec.state != "booked":
                raise UserError(_("Booking dengan status '%s' tidak dapat dibatalkan.") % rec.state)

            hours_before = (rec.session_id.start_datetime - now).total_seconds() / 3600.0
            if hours_before >= window_hours:
                if rec.pass_id:
                    rec.pass_id.refund_reserved_credit()
                rec.state = "cancelled"
                rec.message_post(
                    body=_("Early Cancellation (>= %.1f jam sebelum kelas). Kuota sesi dikembalikan.") % window_hours
                )
            else:
                if rec.pass_id:
                    rec_move = rec.pass_id.consume_reserved_credit(booking_ref=rec.name)
                    if rec_move:
                        rec.recognition_move_id = rec_move.id
                rec.state = "late_cancelled"
                rec.message_post(
                    body=_("Late Cancellation (< %.1f jam sebelum kelas). 1 kuota sesi hangus.") % window_hours
                )

            # Update kapasitas sesi & promosikan waitlist jika memungkinkan
            rec.session_id._sync_capacity_state()
            rec.session_id._promote_next_waitlist()
            rec.session_id._sync_capacity_state()

    def action_override_refund(self):
        """Khusus Owner/Manager: mengembalikan kuota yang hangus akibat Late Cancel / No-Show."""
        if not self.env.user.has_group("yoga_studio_management.group_yoga_manager"):
            raise UserError(_("Hanya Owner / Studio Manager yang berhak melakukan Override Penalty."))

        for rec in self:
            if rec.state not in ("late_cancelled", "no_show"):
                raise UserError(_("Override refund hanya berlaku untuk status Late Cancelled atau No-Show."))
            if rec.pass_id and rec.pass_id.used_credits > 0:
                rec.pass_id.used_credits -= 1
                if rec.pass_id.state == "depleted" and rec.pass_id.remaining_credits > 0:
                    rec.pass_id.state = "active"
                if rec.recognition_move_id:
                    rev_label = _("Pembalikan Pengakuan Pendapatan (Override) - %s") % rec.name
                    rec.pass_id._create_deferred_recognition_entry(
                        rec.pass_id.price_per_credit,
                        label=rev_label,
                        is_reversal=True,
                    )
            rec.state = "cancelled"
            rec.message_post(
                body=_("Override Penalty oleh %s: Status diubah ke Cancelled dan 1 kuota dikembalikan ke Pass.")
                % self.env.user.name
            )

    @api.model
    def _cron_send_class_reminders(self):
        """
        Cron setiap 15 menit (PRD WA-03):
        Mengirim pengingat kelas otomatis H-24 jam dan H-2 jam sebelum kelas dimulai.
        """
        now = fields.Datetime.now()
        window_str = self.env["ir.config_parameter"].sudo().get_param(
            "yoga_studio_management.cancellation_window_hours", "6.0"
        )
        try:
            window_hours = float(window_str)
        except (TypeError, ValueError):
            window_hours = 6.0

        portal_url = self.env["ir.config_parameter"].sudo().get_param(
            "yoga_studio_management.portal_url", "http://localhost:8069"
        )

        # H-24 jam (antara 23 jam hingga 24.5 jam sebelum mulai)
        bookings_24h = self.search([
            ("state", "=", "booked"),
            ("reminder_24h_sent", "=", False),
            ("session_start", ">=", now + timedelta(hours=23)),
            ("session_start", "<=", now + timedelta(hours=24, minutes=30)),
        ])
        for b in bookings_24h:
            dt_local = fields.Datetime.context_timestamp(b, b.session_start)
            deadline_local = fields.Datetime.context_timestamp(
                b, b.session_start - timedelta(hours=window_hours)
            )
            self.env["yoga.whatsapp.log"].send_trigger_message(
                "WA-03",
                b.partner_id,
                {
                    "class_name": b.class_type_id.name,
                    "start_time": dt_local.strftime("%d %b %Y %H:%M"),
                    "cancel_deadline_time": deadline_local.strftime("%d %b %Y %H:%M"),
                    "cancel_link": portal_url,
                },
            )
            b.reminder_24h_sent = True

        # H-2 jam (antara 1.5 jam hingga 2.25 jam sebelum mulai)
        bookings_2h = self.search([
            ("state", "=", "booked"),
            ("reminder_2h_sent", "=", False),
            ("session_start", ">=", now + timedelta(hours=1, minutes=30)),
            ("session_start", "<=", now + timedelta(hours=2, minutes=15)),
        ])
        for b in bookings_2h:
            dt_local = fields.Datetime.context_timestamp(b, b.session_start)
            deadline_local = fields.Datetime.context_timestamp(
                b, b.session_start - timedelta(hours=window_hours)
            )
            self.env["yoga.whatsapp.log"].send_trigger_message(
                "WA-03",
                b.partner_id,
                {
                    "class_name": b.class_type_id.name,
                    "start_time": dt_local.strftime("%d %b %Y %H:%M"),
                    "cancel_deadline_time": deadline_local.strftime("%d %b %Y %H:%M"),
                    "cancel_link": portal_url,
                },
            )
            b.reminder_2h_sent = True
