from odoo import api, fields, models


class ResPartner(models.Model):
    _inherit = "res.partner"

    is_yoga_member = fields.Boolean(
        string="Yoga Member",
        default=False,
        help="Centang jika kontak ini adalah anggota/siswa studio yoga.",
    )
    yoga_experience_level = fields.Selection(
        selection=[
            ("beginner", "Beginner"),
            ("intermediate", "Intermediate"),
            ("advanced", "Advanced"),
        ],
        string="Level Latihan",
        default="beginner",
    )
    yoga_membership_status = fields.Selection(
        selection=[
            ("new", "New / Prospect"),
            ("active", "Active"),
            ("expiring_soon", "Expiring Soon"),
            ("inactive", "Inactive / Churned"),
        ],
        string="Status Keanggotaan",
        default="new",
        tracking=True,
    )
    yoga_birth_date = fields.Date(
        string="Tanggal Lahir",
        help="Digunakan untuk kampanye promo ulang tahun otomatis.",
    )
    yoga_emergency_contact_name = fields.Char(string="Nama Kontak Darurat")
    yoga_emergency_contact_phone = fields.Char(string="No. Telepon Kontak Darurat")

    # Health & Injury Flags (PRD 3.2.A)
    yoga_injury_low_back = fields.Boolean(string="Low Back Pain")
    yoga_injury_knee = fields.Boolean(string="Knee Injury")
    yoga_injury_wrist = fields.Boolean(string="Wrist Sensitive")
    yoga_pregnancy = fields.Boolean(string="Pregnancy / Trimester")
    yoga_medical_notes = fields.Text(
        string="Catatan Medis & Preferensi Detail",
        help="Detail riwayat cedera, alergi, atau kondisi khusus yang wajib diketahui instruktur.",
    )
    yoga_has_medical_alert = fields.Boolean(
        string="Peringatan Medis/Cedera",
        compute="_compute_yoga_has_medical_alert",
        store=True,
    )

    # Digital Liability Waiver
    yoga_waiver_signed = fields.Boolean(
        string="Digital Waiver Disetujui",
        default=False,
        tracking=True,
    )
    yoga_waiver_signed_date = fields.Date(string="Tanggal Persetujuan Waiver")

    # Yoga Passes / Wallet Links (PRD 3.2.B)
    yoga_pass_ids = fields.One2many(
        comodel_name="yoga.member.pass",
        inverse_name="partner_id",
        string="Daftar Paket Yoga",
    )
    yoga_active_pass_count = fields.Integer(
        string="Paket Aktif",
        compute="_compute_yoga_passes",
    )
    yoga_total_remaining_credits = fields.Integer(
        string="Total Sisa Sesi",
        compute="_compute_yoga_passes",
    )

    @api.depends(
        "yoga_injury_low_back",
        "yoga_injury_knee",
        "yoga_injury_wrist",
        "yoga_pregnancy",
        "yoga_medical_notes",
    )
    def _compute_yoga_has_medical_alert(self):
        for partner in self:
            partner.yoga_has_medical_alert = bool(
                partner.yoga_injury_low_back
                or partner.yoga_injury_knee
                or partner.yoga_injury_wrist
                or partner.yoga_pregnancy
                or (partner.yoga_medical_notes and partner.yoga_medical_notes.strip())
            )

    @api.depends("yoga_pass_ids.state", "yoga_pass_ids.remaining_credits")
    def _compute_yoga_passes(self):
        for partner in self:
            active_passes = partner.yoga_pass_ids.filtered(lambda p: p.state == "active")
            partner.yoga_active_pass_count = len(active_passes)
            partner.yoga_total_remaining_credits = sum(active_passes.mapped("remaining_credits"))

    def action_view_yoga_passes(self):
        self.ensure_one()
        return {
            "name": "Dompet Kuota Yoga Member",
            "type": "ir.actions.act_window",
            "res_model": "yoga.member.pass",
            "view_mode": "list,form",
            "domain": [("partner_id", "=", self.id)],
            "context": {"default_partner_id": self.id},
        }
