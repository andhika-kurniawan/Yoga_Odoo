from datetime import timedelta
from odoo import api, fields, models, _
from odoo.exceptions import UserError, ValidationError


class YogaClassSession(models.Model):
    _name = "yoga.class.session"
    _description = "Yoga Class Session"
    _inherit = ["mail.thread", "mail.activity.mixin"]
    _order = "start_datetime asc, id asc"

    name = fields.Char(
        string="Kode Sesi",
        required=True,
        copy=False,
        readonly=True,
        default=lambda self: _("New"),
        tracking=True,
    )
    class_type_id = fields.Many2one(
        comodel_name="yoga.class.type",
        string="Jenis Kelas",
        required=True,
        tracking=True,
    )
    room_id = fields.Many2one(
        comodel_name="yoga.studio.room",
        string="Ruangan Studio",
        required=True,
        tracking=True,
    )
    instructor_id = fields.Many2one(
        comodel_name="hr.employee",
        string="Instruktur Utama",
        required=True,
        domain="[('is_yoga_instructor', '=', True)]",
        tracking=True,
    )
    substitute_instructor_id = fields.Many2one(
        comodel_name="hr.employee",
        string="Instruktur Pengganti",
        domain="[('is_yoga_instructor', '=', True)]",
        tracking=True,
        help="Isi jika instruktur utama berhalangan hadir. Komisi sesi otomatis dialihkan ke instruktur pengganti.",
    )
    substitute_reason = fields.Char(
        string="Alasan Penggantian",
        tracking=True,
    )
    effective_instructor_id = fields.Many2one(
        comodel_name="hr.employee",
        string="Instruktur Mengajar",
        compute="_compute_effective_instructor",
        store=True,
        index=True,
    )

    start_datetime = fields.Datetime(
        string="Waktu Mulai",
        required=True,
        tracking=True,
        index=True,
    )
    end_datetime = fields.Datetime(
        string="Waktu Selesai",
        required=True,
        tracking=True,
    )
    duration_minutes = fields.Integer(
        string="Durasi (Menit)",
        related="class_type_id.duration_minutes",
        readonly=True,
    )

    max_capacity = fields.Integer(
        string="Kapasitas Matras",
        required=True,
        default=20,
        tracking=True,
    )
    booking_ids = fields.One2many(
        comodel_name="yoga.class.booking",
        inverse_name="session_id",
        string="Daftar Peserta & Waitlist",
    )
    booked_count = fields.Integer(
        string="Total Terbooking",
        compute="_compute_booking_counts",
        store=True,
    )
    attended_count = fields.Integer(
        string="Peserta Hadir",
        compute="_compute_booking_counts",
        store=True,
    )
    waitlist_count = fields.Integer(
        string="Antrean Waitlist",
        compute="_compute_booking_counts",
        store=True,
    )
    available_slots = fields.Integer(
        string="Sisa Slot Matras",
        compute="_compute_booking_counts",
        store=True,
    )

    state = fields.Selection(
        selection=[
            ("draft", "Draft"),
            ("open", "Open for Booking"),
            ("full", "Full (Waitlist Active)"),
            ("in_progress", "In Progress"),
            ("completed", "Completed"),
            ("cancelled", "Cancelled"),
        ],
        string="Status Sesi",
        default="draft",
        required=True,
        tracking=True,
        index=True,
    )
    commission_line_id = fields.Many2one(
        comodel_name="yoga.instructor.commission.line",
        string="Baris Komisi Instruktur",
        readonly=True,
        copy=False,
    )
    color = fields.Integer(related="class_type_id.color", store=True)

    _sql_constraints = [
        (
            "check_session_capacity_positive",
            "CHECK(max_capacity > 0)",
            "Kapasitas matras sesi harus lebih dari 0.",
        ),
    ]

    @api.depends("name", "class_type_id.name", "start_datetime")
    def _compute_display_name(self):
        for rec in self:
            if rec.class_type_id and rec.start_datetime:
                dt_local = fields.Datetime.context_timestamp(rec, rec.start_datetime)
                rec.display_name = f"{rec.class_type_id.name} ({dt_local.strftime('%d/%m %H:%M')})"
            else:
                rec.display_name = rec.name or _("Sesi Baru")

    @api.depends("instructor_id", "substitute_instructor_id")
    def _compute_effective_instructor(self):
        for rec in self:
            rec.effective_instructor_id = rec.substitute_instructor_id or rec.instructor_id

    @api.depends("booking_ids.state", "max_capacity")
    def _compute_booking_counts(self):
        for rec in self:
            bookings = rec.booking_ids
            booked = len(bookings.filtered(lambda b: b.state in ("booked", "attended")))
            attended = len(bookings.filtered(lambda b: b.state == "attended"))
            waitlisted = len(bookings.filtered(lambda b: b.state == "waitlisted"))
            rec.booked_count = booked
            rec.attended_count = attended
            rec.waitlist_count = waitlisted
            rec.available_slots = max(0, rec.max_capacity - booked)

    @api.onchange("room_id")
    def _onchange_room_id(self):
        if self.room_id:
            self.max_capacity = self.room_id.max_capacity

    @api.onchange("class_type_id", "start_datetime")
    def _onchange_schedule_time(self):
        if self.start_datetime and self.class_type_id:
            duration = self.class_type_id.duration_minutes or 60
            self.end_datetime = self.start_datetime + timedelta(minutes=duration)

    @api.constrains("start_datetime", "end_datetime", "room_id", "effective_instructor_id", "state")
    def _check_schedule_conflicts(self):
        for rec in self:
            if rec.start_datetime and rec.end_datetime and rec.end_datetime <= rec.start_datetime:
                raise ValidationError(_("Waktu selesai kelas harus lebih lambat dari waktu mulai."))
            if rec.state == "cancelled" or not rec.start_datetime or not rec.end_datetime:
                continue

            overlap_domain = [
                ("id", "!=", rec.id),
                ("state", "!=", "cancelled"),
                ("start_datetime", "<", rec.end_datetime),
                ("end_datetime", ">", rec.start_datetime),
            ]
            if rec.room_id:
                room_conflict = self.search(overlap_domain + [("room_id", "=", rec.room_id.id)], limit=1)
                if room_conflict:
                    raise ValidationError(
                        _("Bentrok Ruangan! Ruangan '%s' sudah digunakan oleh sesi '%s' pada jam tersebut.")
                        % (rec.room_id.name, room_conflict.display_name)
                    )
            if rec.effective_instructor_id:
                inst_conflict = self.search(
                    overlap_domain + [("effective_instructor_id", "=", rec.effective_instructor_id.id)],
                    limit=1,
                )
                if inst_conflict:
                    raise ValidationError(
                        _("Bentrok Instruktur! Instruktur '%s' sudah terjadwal di sesi '%s' pada jam tersebut.")
                        % (rec.effective_instructor_id.name, inst_conflict.display_name)
                    )

    @api.model_create_multi
    def create(self, vals_list):
        for vals in vals_list:
            if vals.get("name", _("New")) == _("New"):
                vals["name"] = self.env["ir.sequence"].next_by_code("yoga.class.session") or _("New")
            if not vals.get("end_datetime") and vals.get("start_datetime") and vals.get("class_type_id"):
                ctype = self.env["yoga.class.type"].browse(vals["class_type_id"])
                start_dt = fields.Datetime.to_datetime(vals["start_datetime"])
                vals["end_datetime"] = start_dt + timedelta(minutes=ctype.duration_minutes or 60)
        return super().create(vals_list)

    def _sync_capacity_state(self):
        for rec in self:
            if rec.state in ("open", "full"):
                new_state = "full" if rec.booked_count >= rec.max_capacity else "open"
                if rec.state != new_state:
                    rec.state = new_state

    def _promote_next_waitlist(self):
        """Mempromosikan antrean waitlist urutan pertama saat ada slot matras yang kosong."""
        self.ensure_one()
        if self.state not in ("open", "full") or self.booked_count >= self.max_capacity:
            return False

        waitlisted_bookings = self.booking_ids.filtered(lambda b: b.state == "waitlisted").sorted(
            key=lambda b: (b.booking_datetime or fields.Datetime.now(), b.id)
        )
        session_date = fields.Date.to_date(self.start_datetime)
        for wl in waitlisted_bookings:
            pass_rec = self.env["yoga.member.pass"].get_fefo_pass_for_member(
                wl.partner_id.id,
                class_type_id=self.class_type_id.id,
                target_date=session_date,
            )
            if not pass_rec:
                wl.message_post(
                    body=_("Gagal promosi otomatis dari Waitlist: member tidak memiliki kuota aktif yang valid.")
                )
                continue

            self.env.cr.execute("SELECT id FROM yoga_member_pass WHERE id = %s FOR UPDATE", [pass_rec.id])
            pass_rec.invalidate_recordset(["remaining_credits", "reserved_credits"])
            if pass_rec.remaining_credits < 1:
                continue

            pass_rec.reserve_credit()
            wl.write({
                "state": "booked",
                "pass_id": pass_rec.id,
            })
            wl.message_post(
                body=_("Dipromosikan otomatis dari Waitlist ke Booked (Pass: %s).") % pass_rec.name
            )
            self.message_post(
                body=_("Member %s otomatis naik dari Waitlist ke daftar peserta (Booked).") % wl.partner_id.name
            )
            dt_local = fields.Datetime.context_timestamp(self, self.start_datetime)
            self.env["yoga.whatsapp.log"].send_trigger_message(
                "WA-04",
                wl.partner_id,
                {
                    "class_name": self.class_type_id.name,
                    "class_datetime": dt_local.strftime("%d %b %Y %H:%M"),
                },
            )
            return wl
        return False

    def action_open(self):
        for rec in self:
            if rec.state != "draft":
                continue
            rec.state = "full" if rec.booked_count >= rec.max_capacity else "open"

    def action_start(self):
        for rec in self:
            if rec.state not in ("open", "full"):
                raise UserError(_("Hanya sesi berstatus Open/Full yang dapat dimulai."))
            rec.state = "in_progress"

    def action_complete(self):
        """
        Penutupan sesi (PRD 3.2.C, 4.3, & 4.4):
        - Peserta yang masih berstatus Booked otomatis ditandai No-Show dan kuotanya hangus.
        - Sisa antrean Waitlist dibatalkan tanpa pemotongan kuota.
        - Menghasilkan baris komisi instruktur 3-lapis secara otomatis.
        """
        params = self.env["ir.config_parameter"].sudo()
        include_noshow = params.get_param("yoga_studio_management.commission_include_noshow", "False") == "True"
        pay_below_quorum = params.get_param("yoga_studio_management.commission_pay_below_quorum", "True") == "True"
        CommissionLine = self.env["yoga.instructor.commission.line"]

        for rec in self:
            if rec.state not in ("open", "full", "in_progress"):
                raise UserError(_("Sesi harus berstatus Open/Full/In Progress untuk diselesaikan."))

            no_show_bookings = rec.booking_ids.filtered(lambda b: b.state == "booked")
            for b in no_show_bookings:
                if b.pass_id:
                    rec_move = b.pass_id.consume_reserved_credit(booking_ref=b.name)
                    if rec_move:
                        b.recognition_move_id = rec_move.id
                b.state = "no_show"
                b.message_post(body=_("Otomatis ditandai No-Show saat sesi ditutup; 1 kuota sesi hangus."))

            waitlist_bookings = rec.booking_ids.filtered(lambda b: b.state == "waitlisted")
            if waitlist_bookings:
                waitlist_bookings.write({"state": "cancelled"})

            rec.state = "completed"

            # Hitung Komisi Instruktur Otomatis (PRD 4.4)
            if not rec.commission_line_id and rec.effective_instructor_id:
                if include_noshow:
                    valid_states = ("attended", "late_cancelled", "no_show")
                else:
                    valid_states = ("attended",)
                headcount_valid = len(rec.booking_ids.filtered(lambda b: b.state in valid_states))

                base_fee = (rec.class_type_id.base_session_fee or 0.0) * (
                    rec.effective_instructor_id.yoga_session_fee_multiplier or 1.0
                )
                quorum = rec.class_type_id.minimum_quorum or 0
                if not pay_below_quorum and quorum > 0 and headcount_valid < quorum:
                    base_fee = base_fee * (headcount_valid / float(quorum))

                headcount_bonus = CommissionLine.compute_tiered_bonus(headcount_valid)
                session_dt_local = fields.Datetime.context_timestamp(rec, rec.start_datetime)
                comm_line = CommissionLine.create({
                    "session_id": rec.id,
                    "instructor_id": rec.effective_instructor_id.id,
                    "session_date": session_dt_local.date(),
                    "class_type_id": rec.class_type_id.id,
                    "headcount_valid": headcount_valid,
                    "base_session_fee": base_fee,
                    "headcount_bonus": headcount_bonus,
                })
                rec.commission_line_id = comm_line.id

            rec.message_post(
                body=_("Sesi kelas selesai. Total hadir: %s peserta, No-Show: %s peserta.")
                % (rec.attended_count, len(no_show_bookings))
            )

    def action_cancel(self):
        """Pembatalan darurat oleh studio: semua kuota peserta Booked dikembalikan 100% & kirim WA-07."""
        dt_local = False
        for rec in self:
            if rec.state == "completed":
                raise UserError(_("Sesi yang sudah selesai tidak dapat dibatalkan."))
            dt_local = fields.Datetime.context_timestamp(rec, rec.start_datetime)
            for b in rec.booking_ids.filtered(lambda x: x.state == "booked"):
                if b.pass_id:
                    b.pass_id.refund_reserved_credit()
                b.state = "cancelled"
                b.message_post(body=_("Booking dibatalkan karena sesi kelas dibatalkan oleh studio (kuota dikembalikan 100%)."))
                self.env["yoga.whatsapp.log"].send_trigger_message(
                    "WA-07",
                    b.partner_id,
                    {
                        "class_name": rec.class_type_id.name,
                        "class_datetime": dt_local.strftime("%d %b %Y %H:%M"),
                    },
                )
            rec.booking_ids.filtered(lambda x: x.state == "waitlisted").write({"state": "cancelled"})
            rec.state = "cancelled"
