from odoo import api, fields, models, _
from odoo.exceptions import UserError, ValidationError


class YogaInstructorCommissionTier(models.Model):
    _name = "yoga.instructor.commission.tier"
    _description = "Tiered Headcount Bonus Rule"
    _order = "min_participants asc, id asc"

    name = fields.Char(
        string="Nama Tier",
        required=True,
        help="Contoh: Tier 1 (1–5 Peserta), Tier 2 (6–12 Peserta), Tier 3 (13+ Peserta)",
    )
    sequence = fields.Integer(default=10)
    min_participants = fields.Integer(
        string="Minimal Peserta",
        required=True,
        default=1,
    )
    max_participants = fields.Integer(
        string="Maksimal Peserta (0 = Tanpa Batas)",
        default=0,
        help="Isi 0 jika berlaku untuk semua peserta di atas minimal (misal 13+).",
    )
    currency_id = fields.Many2one(
        comodel_name="res.currency",
        default=lambda self: self.env.company.currency_id,
    )
    bonus_per_participant = fields.Monetary(
        string="Bonus per Peserta",
        currency_field="currency_id",
        required=True,
        default=0.0,
        help="Nominal tambahan per peserta dalam rentang tier ini.",
    )
    active = fields.Boolean(default=True)

    @api.constrains("min_participants", "max_participants", "bonus_per_participant")
    def _check_tier_values(self):
        for rec in self:
            if rec.min_participants < 1:
                raise ValidationError(_("Minimal peserta harus >= 1."))
            if rec.max_participants and rec.max_participants < rec.min_participants:
                raise ValidationError(_("Maksimal peserta tidak boleh lebih kecil dari minimal peserta."))
            if rec.bonus_per_participant < 0:
                raise ValidationError(_("Bonus per peserta tidak boleh negatif."))


class YogaInstructorCommissionLine(models.Model):
    _name = "yoga.instructor.commission.line"
    _description = "Instructor Session Commission Line"
    _inherit = ["mail.thread", "mail.activity.mixin"]
    _order = "session_date desc, id desc"

    name = fields.Char(
        string="Kode Komisi",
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
        index=True,
    )
    instructor_id = fields.Many2one(
        comodel_name="hr.employee",
        string="Instruktur",
        required=True,
        domain="[('is_yoga_instructor', '=', True)]",
        tracking=True,
        index=True,
    )
    session_date = fields.Date(
        string="Tanggal Sesi",
        required=True,
        index=True,
    )
    class_type_id = fields.Many2one(
        comodel_name="yoga.class.type",
        string="Jenis Kelas",
        required=True,
    )
    headcount_valid = fields.Integer(
        string="Jumlah Peserta Valid",
        required=True,
        default=0,
        help="Jumlah peserta yang dihitung untuk bonus headcount.",
    )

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
    base_session_fee = fields.Monetary(
        string="Fee Mengajar per Sesi",
        currency_field="currency_id",
        required=True,
        tracking=True,
    )
    headcount_bonus = fields.Monetary(
        string="Bonus Headcount Berjenjang",
        currency_field="currency_id",
        required=True,
        tracking=True,
    )
    total_commission = fields.Monetary(
        string="Total Komisi Sesi",
        currency_field="currency_id",
        compute="_compute_total_commission",
        store=True,
    )
    payout_id = fields.Many2one(
        comodel_name="yoga.instructor.payout",
        string="Slip Rekapitulasi Gaji",
        readonly=True,
        copy=False,
        ondelete="set null",
    )
    state = fields.Selection(
        selection=[
            ("draft", "Draft"),
            ("approved", "Approved"),
            ("paid", "Paid"),
            ("cancelled", "Cancelled"),
        ],
        string="Status",
        default="draft",
        required=True,
        tracking=True,
        index=True,
    )

    _sql_constraints = [
        (
            "unique_session_commission",
            "UNIQUE(session_id)",
            "Komisi untuk sesi kelas ini sudah pernah dicatat.",
        ),
    ]

    @api.depends("base_session_fee", "headcount_bonus")
    def _compute_total_commission(self):
        for rec in self:
            rec.total_commission = rec.base_session_fee + rec.headcount_bonus

    @api.model_create_multi
    def create(self, vals_list):
        for vals in vals_list:
            if vals.get("name", _("New")) == _("New"):
                vals["name"] = self.env["ir.sequence"].next_by_code("yoga.instructor.commission.line") or _("New")
        return super().create(vals_list)

    def action_approve(self):
        if not self.env.user.has_group("yoga_studio_management.group_yoga_manager"):
            raise UserError(_("Hanya Owner / Studio Manager yang dapat menyetujui komisi instruktur."))
        for rec in self:
            if rec.state == "draft":
                rec.state = "approved"

    def action_cancel(self):
        for rec in self:
            if rec.state == "paid":
                raise UserError(_("Komisi yang sudah dibayar tidak dapat dibatalkan."))
            rec.state = "cancelled"

    @api.model
    def compute_tiered_bonus(self, headcount):
        """
        Menghitung Tiered Headcount Bonus secara progresif per bracket (PRD 3.2.D & 4.4):
        Contoh 14 peserta -> Tier 1 (1-5: 0), Tier 2 (6-12: 7*20rb = 140rb), Tier 3 (13+: 2*30rb = 60rb) => 200rb.
        """
        if headcount <= 0:
            return 0.0
        tiers = self.env["yoga.instructor.commission.tier"].search([("active", "=", True)], order="min_participants asc")
        total_bonus = 0.0
        for tier in tiers:
            lower_bound = max(0, tier.min_participants - 1)
            upper_bound = tier.max_participants if tier.max_participants > 0 else headcount
            count_in_tier = max(0, min(headcount, upper_bound) - lower_bound)
            total_bonus += count_in_tier * tier.bonus_per_participant
        return total_bonus


class YogaInstructorPayout(models.Model):
    _name = "yoga.instructor.payout"
    _description = "Instructor Monthly Commission & Payroll Slip"
    _inherit = ["mail.thread", "mail.activity.mixin"]
    _order = "date_to desc, id desc"

    name = fields.Char(
        string="No. Slip Gaji",
        required=True,
        copy=False,
        readonly=True,
        default=lambda self: _("New"),
        tracking=True,
    )
    instructor_id = fields.Many2one(
        comodel_name="hr.employee",
        string="Instruktur",
        required=True,
        domain="[('is_yoga_instructor', '=', True)]",
        tracking=True,
    )
    date_from = fields.Date(string="Periode Dari", required=True, tracking=True)
    date_to = fields.Date(string="Periode Sampai", required=True, tracking=True)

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

    commission_line_ids = fields.One2many(
        comodel_name="yoga.instructor.commission.line",
        inverse_name="payout_id",
        string="Rincian Komisi Sesi",
    )
    total_sessions = fields.Integer(
        string="Total Sesi Mengajar",
        compute="_compute_payout_totals",
        store=True,
    )
    total_headcount = fields.Integer(
        string="Total Peserta Valid",
        compute="_compute_payout_totals",
        store=True,
    )
    base_salary = fields.Monetary(
        string="Lapis 1: Gaji Pokok",
        currency_field="currency_id",
        tracking=True,
    )
    total_session_fee = fields.Monetary(
        string="Lapis 2: Total Fee Sesi (YOGA_SESSION_FEE)",
        currency_field="currency_id",
        compute="_compute_payout_totals",
        store=True,
    )
    total_headcount_bonus = fields.Monetary(
        string="Lapis 3: Total Bonus Headcount (YOGA_HEADCOUNT_BONUS)",
        currency_field="currency_id",
        compute="_compute_payout_totals",
        store=True,
    )
    tax_deduction = fields.Monetary(
        string="Potongan PPh 21 / Kasbon",
        currency_field="currency_id",
        default=0.0,
        tracking=True,
    )
    net_payout = fields.Monetary(
        string="Total Gaji Bersih (Take Home Pay)",
        currency_field="currency_id",
        compute="_compute_payout_totals",
        store=True,
    )
    state = fields.Selection(
        selection=[
            ("draft", "Draft"),
            ("approved", "Approved"),
            ("paid", "Paid"),
            ("cancelled", "Cancelled"),
        ],
        string="Status",
        default="draft",
        required=True,
        tracking=True,
    )
    notes = fields.Text(string="Catatan Slip Gaji")

    @api.onchange("instructor_id")
    def _onchange_instructor_id(self):
        if self.instructor_id:
            self.base_salary = self.instructor_id.yoga_base_salary or 0.0

    @api.depends(
        "base_salary",
        "tax_deduction",
        "commission_line_ids.base_session_fee",
        "commission_line_ids.headcount_bonus",
        "commission_line_ids.headcount_valid",
        "commission_line_ids.state",
    )
    def _compute_payout_totals(self):
        for rec in self:
            valid_lines = rec.commission_line_ids.filtered(lambda l: l.state != "cancelled")
            rec.total_sessions = len(valid_lines)
            rec.total_headcount = sum(valid_lines.mapped("headcount_valid"))
            rec.total_session_fee = sum(valid_lines.mapped("base_session_fee"))
            rec.total_headcount_bonus = sum(valid_lines.mapped("headcount_bonus"))
            rec.net_payout = (
                rec.base_salary
                + rec.total_session_fee
                + rec.total_headcount_bonus
                - rec.tax_deduction
            )

    @api.model_create_multi
    def create(self, vals_list):
        for vals in vals_list:
            if vals.get("name", _("New")) == _("New"):
                vals["name"] = self.env["ir.sequence"].next_by_code("yoga.instructor.payout") or _("New")
        return super().create(vals_list)

    def action_fetch_commissions(self):
        """Mengambil seluruh baris komisi berstatus Draft/Approved yang belum masuk slip gaji pada periode ini."""
        for rec in self:
            if rec.state != "draft":
                raise UserError(_("Hanya slip berstatus Draft yang dapat menarik data komisi."))
            lines = self.env["yoga.instructor.commission.line"].search([
                ("instructor_id", "=", rec.instructor_id.id),
                ("session_date", ">=", rec.date_from),
                ("session_date", "<=", rec.date_to),
                ("state", "in", ("draft", "approved")),
                ("payout_id", "=", False),
            ])
            if not lines:
                raise UserError(_("Tidak ada baris komisi baru yang ditemukan pada periode tersebut."))
            lines.write({"payout_id": rec.id})
            if not rec.base_salary and rec.instructor_id.yoga_base_salary:
                rec.base_salary = rec.instructor_id.yoga_base_salary

    def action_approve(self):
        if not (
            self.env.user.has_group("yoga_studio_management.group_yoga_manager")
            or self.env.user.has_group("yoga_studio_management.group_yoga_finance")
        ):
            raise UserError(_("Hanya Manager atau Finance yang berhak menyetujui Slip Gaji."))
        for rec in self:
            rec.commission_line_ids.filtered(lambda l: l.state == "draft").write({"state": "approved"})
            rec.state = "approved"

    def action_mark_paid(self):
        if not (
            self.env.user.has_group("yoga_studio_management.group_yoga_manager")
            or self.env.user.has_group("yoga_studio_management.group_yoga_finance")
        ):
            raise UserError(_("Hanya Manager atau Finance yang berhak menandai Slip Gaji sudah dibayar."))
        for rec in self:
            if rec.state != "approved":
                raise UserError(_("Slip harus berstatus Approved sebelum ditandai Paid."))
            rec.commission_line_ids.filtered(lambda l: l.state != "cancelled").write({"state": "paid"})
            rec.state = "paid"
            rec.message_post(body=_("Slip gaji telah ditandai Lunas (Paid) sebesar %s.") % rec.net_payout)

    def action_cancel(self):
        for rec in self:
            if rec.state == "paid":
                raise UserError(_("Slip gaji yang sudah Paid tidak dapat dibatalkan."))
            rec.commission_line_ids.write({"payout_id": False})
            rec.state = "cancelled"
