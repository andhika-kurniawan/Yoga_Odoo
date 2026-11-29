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
                if not vals.get("expiry_date") and vals.get("start_date") and vals.get("validity_days"):
                    start = fields.Date.to_date(vals["start_date"])
                    vals["expiry_date"] = start + timedelta(days=vals["validity_days"])
        return super().create(vals_list)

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
        if not class_type_id:
            return passes[:1]

        # Filter pass yang mengizinkan class_type_id (atau pass bersifat all-access)
        for p in passes:
            if not p.allowed_class_type_ids or class_type_id in p.allowed_class_type_ids.ids:
                return p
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
