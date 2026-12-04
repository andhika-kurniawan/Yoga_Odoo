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
        default=60,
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
        default=10,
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

    @api.model_create_multi
    def create(self, vals_list):
        for vals in vals_list:
            if vals.get("name", _("New")) == _("New"):
                vals["name"] = self.env["ir.sequence"].next_by_code("yoga.member.pass") or _("New")
            # Auto set initial values from product if not provided
            if vals.get("product_id"):
                product = self.env["product.product"].browse(vals["product_id"])
                if not vals.get("total_credits") and product.session_credits:
                    vals["total_credits"] = product.session_credits
                if not vals.get("validity_days") and product.validity_days:
                    vals["validity_days"] = product.validity_days
                if not vals.get("allowed_class_type_ids") and product.allowed_class_type_ids:
                    vals["allowed_class_type_ids"] = [(6, 0, product.allowed_class_type_ids.ids)]
                if not vals.get("purchase_price") and product.lst_price:
                    vals["purchase_price"] = product.lst_price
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

    def consume_reserved_credit(self):
        self.ensure_one()
        if self.reserved_credits > 0:
            self.reserved_credits -= 1
        self.used_credits += 1

    @api.model
    def _cron_check_pass_expiry(self):
        """
        Cron harian (09:00):
        1. Menandai paket aktif yang melewati expiry_date menjadi 'expired'.
        2. Mengirim pengingat WhatsApp WA-06 (H-7 dan H-3 sebelum kedaluwarsa).
        """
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

        today = fields.Date.context_today(self)
        expired_passes = self.search([
            ("state", "=", "active"),
            ("expiry_date", "<", today),
        ])
        for p in expired_passes:
            p.state = "expired"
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
