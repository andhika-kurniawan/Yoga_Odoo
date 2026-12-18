from datetime import timedelta
from odoo import api, fields, models, _
from odoo.exceptions import UserError


class YogaMemberPass(models.Model):
    _name = "yoga.member.pass"
    _description = "Yoga Member Class Pass"
    _inherit = ["mail.thread", "mail.activity.mixin"]
    _order = "expiry_date asc, id asc"

    name = fields.Char(
        string="Kode Pass",
        required=True,
        copy=False,
        readonly=True,
        default=lambda self: _("New"),
        tracking=True,
    )
    partner_id = fields.Many2one(
        comodel_name="res.partner",
        string="Member Yoga",
        required=True,
        tracking=True,
        domain="[('is_yoga_member', '=', True)]",
        index=True,
    )
    product_id = fields.Many2one(
        comodel_name="product.product",
        string="Paket Kelas",
        required=True,
        domain="[('is_yoga_pass', '=', True)]",
    )
    state = fields.Selection(
        selection=[
            ("draft", "Draft"),
            ("active", "Active"),
            ("frozen", "Frozen / Cuti"),
            ("depleted", "Habis / Depleted"),
            ("expired", "Kedaluwarsa / Expired"),
            ("cancelled", "Cancelled"),
        ],
        string="Status Paket",
        default="draft",
        required=True,
        tracking=True,
        index=True,
    )
    start_date = fields.Date(
        string="Tanggal Mulai",
        default=fields.Date.context_today,
        tracking=True,
    )
    validity_days = fields.Integer(
        string="Masa Aktif (Hari)",
        default=0,
        required=True,
    )
    expiry_date = fields.Date(
        string="Tanggal Kedaluwarsa",
        tracking=True,
        index=True,
    )

    total_credits = fields.Integer(
        string="Total Kuota Sesi",
        required=True,
        default=0,
        tracking=True,
    )
    reserved_credits = fields.Integer(
        string="Kuota Dibooking (Reserved)",
        default=0,
        tracking=True,
        help="Kuota yang sedang di-hold untuk jadwal kelas mendatang.",
    )
    used_credits = fields.Integer(
        string="Kuota Digunakan (Used)",
        default=0,
        tracking=True,
        help="Kuota yang sudah dipakai hadir atau hangus akibat Late Cancel/No-Show.",
    )
    remaining_credits = fields.Integer(
        string="Sisa Kuota Tersedia",
        compute="_compute_remaining_credits",
        store=True,
        index=True,
        help="Sisa kuota bersih yang masih bisa dipakai booking (Total - Reserved - Used).",
    )

    allowed_class_type_ids = fields.Many2many(
        comodel_name="yoga.class.type",
        string="Akses Jenis Kelas",
        help="Jika kosong, paket ini berlaku untuk semua jenis kelas.",
    )

    freeze_count = fields.Integer(string="Jumlah Frekuensi Cuti", default=0, copy=False)
    frozen_date = fields.Date(string="Tanggal Mulai Freeze", copy=False)
    freeze_days_used = fields.Integer(string="Total Hari Cuti Terpakai", default=0, copy=False)
    expiry_warn_7d_sent = fields.Boolean(default=False, copy=False)
    expiry_warn_3d_sent = fields.Boolean(default=False, copy=False)

    # Financial Valuation & Deferred Revenue Tracking (PRD 3.2.E.2 & 5.5 #2)
    company_id = fields.Many2one(
        comodel_name="res.company",
        default=lambda self: self.env.company,
        required=True,
    )
    currency_id = fields.Many2one(
        comodel_name="res.currency",
        related="company_id.currency_id",
        store=True,
    )
    purchase_price = fields.Monetary(
        string="Harga Beli Paket",
        currency_field="currency_id",
        default=0.0,
        tracking=True,
    )
    price_per_credit = fields.Monetary(
        string="Nilai per Sesi",
        currency_field="currency_id",
        compute="_compute_pass_valuation",
        store=True,
    )
    unredeemed_value = fields.Monetary(
        string="Kewajiban Sisa Kuota (Deferred)",
        currency_field="currency_id",
        compute="_compute_pass_valuation",
        store=True,
        help="Nilai rupiah sisa kuota yang belum digunakan (Remaining Credits x Nilai per Sesi).",
    )
    recognized_revenue = fields.Monetary(
        string="Pendapatan Terealisasi (Used)",
        currency_field="currency_id",
        compute="_compute_pass_valuation",
        store=True,
    )
    activation_rule = fields.Selection(
        related="product_id.activation_rule",
        string="Aturan Aktivasi",
        store=True,
    )
    invoice_line_id = fields.Many2one(
        comodel_name="account.move.line",
        string="Sumber Baris Invoice",
        readonly=True,
        copy=False,
        ondelete="set null",
    )
    pos_order_line_id = fields.Many2one(
        comodel_name="pos.order.line",
        string="Sumber Baris POS",
        readonly=True,
        copy=False,
        ondelete="set null",
    )
    revenue_move_ids = fields.One2many(
        comodel_name="account.move",
        inverse_name="yoga_pass_id",
        string="Jurnal Akuntansi (Deferred)",
        readonly=True,
    )

    @api.onchange("product_id")
    def _onchange_product_id(self):
        if not self.product_id:
            return
        tmpl = self.product_id.product_tmpl_id
        self.total_credits = tmpl.session_credits or 1
        self.validity_days = tmpl.validity_days or 30
        self.allowed_class_type_ids = [(6, 0, tmpl.allowed_class_type_ids.ids)]
        self.purchase_price = self.product_id.lst_price
        if not self.start_date:
            self.start_date = fields.Date.context_today(self)
        if self.start_date and self.validity_days:
            self.expiry_date = self.start_date + timedelta(days=self.validity_days)

    @api.onchange("start_date", "validity_days")
    def _onchange_dates(self):
        if self.start_date and self.validity_days and self.validity_days > 0:
            self.expiry_date = self.start_date + timedelta(days=self.validity_days)

    @api.model_create_multi
    def create(self, vals_list):
        for vals in vals_list:
            if vals.get("name", _("New")) == _("New"):
                vals["name"] = self.env["ir.sequence"].next_by_code("yoga.member.pass") or _("New")
            # Auto set initial values from product if not provided or zero
            if vals.get("product_id"):
                product = self.env["product.product"].browse(vals["product_id"])
                tmpl = product.product_tmpl_id
                if not vals.get("total_credits") or vals["total_credits"] <= 0:
                    vals["total_credits"] = tmpl.session_credits or 1
                if not vals.get("validity_days") or vals["validity_days"] <= 0:
                    vals["validity_days"] = tmpl.validity_days or 30
                if not vals.get("allowed_class_type_ids") and tmpl.allowed_class_type_ids:
                    vals["allowed_class_type_ids"] = [(6, 0, tmpl.allowed_class_type_ids.ids)]
                if not vals.get("purchase_price") and product.lst_price:
                    vals["purchase_price"] = product.lst_price
                if not vals.get("start_date"):
                    vals["start_date"] = fields.Date.context_today(self)
                if not vals.get("expiry_date") and vals.get("start_date") and vals.get("validity_days"):
                    start = fields.Date.to_date(vals["start_date"])
                    vals["expiry_date"] = start + timedelta(days=vals["validity_days"])
        return super().create(vals_list)

    @api.depends("purchase_price", "total_credits", "remaining_credits", "used_credits")
    def _compute_pass_valuation(self):
        for rec in self:
            per_credit = (rec.purchase_price / float(rec.total_credits)) if rec.total_credits > 0 else 0.0
            rec.price_per_credit = per_credit
            rec.unredeemed_value = rec.remaining_credits * per_credit
            rec.recognized_revenue = rec.used_credits * per_credit

    @api.depends("total_credits", "reserved_credits", "used_credits")
    def _compute_remaining_credits(self):
        for rec in self:
            rec.remaining_credits = max(0, rec.total_credits - rec.reserved_credits - rec.used_credits)
            # Check depletion state transition
            if rec.state == "active" and rec.remaining_credits == 0 and rec.reserved_credits == 0:
                rec.state = "depleted"

    def action_activate(self):
        for rec in self:
            if not rec.start_date:
                rec.start_date = fields.Date.context_today(self)
            if not rec.expiry_date and rec.validity_days:
                rec.expiry_date = rec.start_date + timedelta(days=rec.validity_days)
            rec.state = "active"
            rec.message_post(body=_("Paket berhasil diaktifkan dengan sisa kuota %s sesi.") % rec.remaining_credits)
            self.env["yoga.whatsapp.log"].send_trigger_message(
                "WA-01",
                rec.partner_id,
                {
                    "pass_name": rec.product_id.display_name,
                    "total_credits": rec.total_credits,
                    "expiry_date": rec.expiry_date.strftime("%d %b %Y") if rec.expiry_date else "-",
                },
            )

    def action_cancel(self):
        for rec in self:
            if rec.reserved_credits > 0:
                raise UserError(_("Tidak dapat membatalkan paket yang masih memiliki kuota ter-booking."))
            rec.state = "cancelled"

    def action_unfreeze(self):
        today = fields.Date.context_today(self)
        for rec in self:
            if rec.state != "frozen":
                raise UserError(_("Paket tidak sedang dalam status Cuti/Freeze."))
            # Add paused duration to expiry date
            if rec.frozen_date:
                delta_days = (today - rec.frozen_date).days
                if delta_days > 0 and rec.expiry_date:
                    rec.expiry_date = rec.expiry_date + timedelta(days=delta_days)
                    rec.freeze_days_used += delta_days
            rec.state = "active"
            rec.frozen_date = False
            rec.message_post(body=_("Status cuti/freeze berakhir. Paket aktif kembali."))

    # =========================================================================
    # FEFO (FIRST-EXPIRED, FIRST-OUT) ENGINE & WALLET OPERATIONS (PRD 3.2.B)
    # =========================================================================
    @api.model
    def get_fefo_pass_for_member(self, partner_id, class_type_id=None, target_date=None):
        """
        Mencari paket aktif milik member yang memiliki sisa kuota,
        masih berlaku hingga target_date (tanggal kelas), mendukung tipe kelas yang dipesan,
        dan diurutkan berdasarkan expiry_date ASC (FEFO).
        """
        check_date = fields.Date.to_date(target_date) if target_date else fields.Date.context_today(self)
        domain = [
            ("partner_id", "=", partner_id),
            ("state", "=", "active"),
            ("remaining_credits", ">", 0),
            ("expiry_date", ">=", check_date),
        ]
        passes = self.search(domain, order="expiry_date asc, id asc")
        # Filter pass aktif yang mengizinkan class_type_id (atau pass bersifat all-access)
        for p in passes:
            if not class_type_id or not p.allowed_class_type_ids or class_type_id in p.allowed_class_type_ids.ids:
                return p

        # Jika belum ada pass aktif, cek pass draft dengan aturan aktivasi 'first_booking'
        draft_passes = self.search(
            [
                ("partner_id", "=", partner_id),
                ("state", "=", "draft"),
                ("activation_rule", "=", "first_booking"),
                ("remaining_credits", ">", 0),
            ],
            order="id asc",
        )
        for dp in draft_passes:
            if not class_type_id or not dp.allowed_class_type_ids or class_type_id in dp.allowed_class_type_ids.ids:
                dp.start_date = fields.Date.context_today(self)
                dp.expiry_date = dp.start_date + timedelta(days=dp.validity_days or 60)
                if dp.expiry_date >= check_date:
                    dp.action_activate()
                    return dp
        return self.browse()

    def reserve_credit(self):
        self.ensure_one()
        if self.remaining_credits < 1:
            raise UserError(_("Sisa kuota paket %s tidak mencukupi untuk melakukan reservasi.") % self.name)
        self.reserved_credits += 1

    def refund_reserved_credit(self):
        self.ensure_one()
        if self.reserved_credits > 0:
            self.reserved_credits -= 1

    def consume_reserved_credit(self, booking_ref=None):
        self.ensure_one()
        if self.reserved_credits > 0:
            self.reserved_credits -= 1
        self.used_credits += 1
        label = _("Pengakuan Pendapatan Sesi - %s (%s)") % (self.name, booking_ref or _("Kehadiran/Hangus"))
        return self._create_deferred_recognition_entry(self.price_per_credit, label=label)

    # =========================================================================
    # DEFERRED REVENUE ACCOUNTING AUTOMATION (PRD 3.2.E.2 & FASE 2)
    # =========================================================================
    def _get_deferred_revenue_config(self):
        params = self.env["ir.config_parameter"].sudo()
        enabled = params.get_param("yoga_studio_management.deferred_revenue_enabled", "False") == "True"
        if not enabled:
            return None

        def _get_rec(model_name, key):
            val = params.get_param(key)
            if val and str(val).isdigit():
                rec = self.env[model_name].sudo().browse(int(val))
                if rec.exists():
                    return rec
            return self.env[model_name].browse()

        journal = _get_rec("account.journal", "yoga_studio_management.deferred_journal_id")
        if not journal:
            journal = self.env["account.journal"].sudo().search(
                [("company_id", "=", self.company_id.id), ("type", "=", "general")], limit=1
            )
        liability_acc = _get_rec("account.account", "yoga_studio_management.deferred_liability_account_id")
        earned_acc = _get_rec("account.account", "yoga_studio_management.earned_revenue_account_id")
        breakage_acc = _get_rec("account.account", "yoga_studio_management.breakage_revenue_account_id") or earned_acc
        clearing_acc = _get_rec("account.account", "yoga_studio_management.qris_clearing_account_id")

        return {
            "journal": journal,
            "liability_acc": liability_acc,
            "earned_acc": earned_acc,
            "breakage_acc": breakage_acc,
            "clearing_acc": clearing_acc,
        }

    def _create_deferred_recognition_entry(self, amount, label, is_breakage=False, is_reversal=False):
        self.ensure_one()
        if not amount or amount <= 0:
            return self.env["account.move"]
        cfg = self._get_deferred_revenue_config()
        if not cfg:
            return self.env["account.move"]

        journal = cfg["journal"]
        liability_acc = cfg["liability_acc"]
        revenue_acc = cfg["breakage_acc"] if is_breakage else cfg["earned_acc"]
        if not (journal and liability_acc and revenue_acc):
            return self.env["account.move"]

        debit_acc = revenue_acc if is_reversal else liability_acc
        credit_acc = liability_acc if is_reversal else revenue_acc
        today = fields.Date.context_today(self)

        move = self.env["account.move"].sudo().create({
            "move_type": "entry",
            "journal_id": journal.id,
            "date": today,
            "ref": label,
            "yoga_pass_id": self.id,
            "line_ids": [
                (0, 0, {
                    "account_id": debit_acc.id,
                    "partner_id": self.partner_id.id,
                    "name": label,
                    "debit": amount,
                    "credit": 0.0,
                }),
                (0, 0, {
                    "account_id": credit_acc.id,
                    "partner_id": self.partner_id.id,
                    "name": label,
                    "debit": 0.0,
                    "credit": amount,
                }),
            ],
        })
        move.action_post()
        return move

    def action_expire_with_breakage(self):
        """Menandai paket kedaluwarsa & mengakui sisa kuota hangus sebagai Breakage Revenue."""
        for rec in self:
            if rec.state not in ("active", "frozen"):
                continue
            breakage_val = rec.unredeemed_value
            rec.state = "expired"
            if breakage_val > 0:
                label = _("Pengakuan Breakage Kuota Kedaluwarsa - %s (%s sesi)") % (rec.name, rec.remaining_credits)
                move = rec._create_deferred_recognition_entry(breakage_val, label=label, is_breakage=True)
                if move:
                    rec.message_post(
                        body=_("Paket kedaluwarsa. Jurnal Breakage Revenue %s telah diposting.") % move.name
                    )

    @api.model
    def _cron_check_pass_expiry(self):
        """
        Cron harian (09:00):
        1. Auto-aktivasi pass 'first_booking' setelah 14 hari sejak pembelian.
        2. Menandai paket aktif yang melewati expiry_date menjadi 'expired' + posting Breakage Revenue.
        3. Mengirim pengingat WhatsApp WA-06 (H-7 dan H-3 sebelum kedaluwarsa).
        """
        today = fields.Date.context_today(self)
        # Auto-aktivasi pass 'first_booking' yang sudah melebihi batas 14 hari sejak pembelian (PRD 3.2.B.1)
        cutoff_14d = fields.Datetime.now() - timedelta(days=14)
        stale_draft_passes = self.search([
            ("state", "=", "draft"),
            ("activation_rule", "=", "first_booking"),
            ("create_date", "<=", cutoff_14d),
        ])
        for dp in stale_draft_passes:
            dp.start_date = today
            dp.expiry_date = today + timedelta(days=dp.validity_days or 60)
            dp.action_activate()
            dp.message_post(body=_("Diaktifkan otomatis karena melewati batas maksimal aktivasi 14 hari sejak pembelian."))

        expired_passes = self.search([
            ("state", "=", "active"),
            ("expiry_date", "<", today),
        ])
        for p in expired_passes:
            p.action_expire_with_breakage()
            p.message_post(body=_("Paket otomatis berstatus Expired karena melewati tanggal %s.") % p.expiry_date)

        # WA-06 H-7 Warning
        target_7d = today + timedelta(days=7)
        passes_7d = self.search([
            ("state", "=", "active"),
            ("remaining_credits", ">", 0),
            ("expiry_date", "=", target_7d),
            ("expiry_warn_7d_sent", "=", False),
        ])
        for p in passes_7d:
            self.env["yoga.whatsapp.log"].send_trigger_message(
                "WA-06",
                p.partner_id,
                {
                    "remaining_credits": p.remaining_credits,
                    "expiry_date": p.expiry_date.strftime("%d %b %Y"),
                },
            )
            p.expiry_warn_7d_sent = True

        # WA-06 H-3 Warning
        target_3d = today + timedelta(days=3)
        passes_3d = self.search([
            ("state", "=", "active"),
            ("remaining_credits", ">", 0),
            ("expiry_date", "=", target_3d),
            ("expiry_warn_3d_sent", "=", False),
        ])
        for p in passes_3d:
            self.env["yoga.whatsapp.log"].send_trigger_message(
                "WA-06",
                p.partner_id,
                {
                    "remaining_credits": p.remaining_credits,
                    "expiry_date": p.expiry_date.strftime("%d %b %Y"),
                },
            )
            p.expiry_warn_3d_sent = True
