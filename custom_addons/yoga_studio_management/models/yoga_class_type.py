from odoo import fields, models


class YogaClassType(models.Model):
    _name = "yoga.class.type"
    _description = "Yoga Class Type"
    _inherit = ["mail.thread", "mail.activity.mixin"]
    _order = "category, name"

    name = fields.Char(
        string="Nama Jenis Kelas",
        required=True,
        tracking=True,
        help="Contoh: Morning Vinyasa Flow, Aerial Yoga Beginner, Yin & Sound Healing",
    )
    code = fields.Char(string="Kode Kelas", copy=False)
    category = fields.Selection(
        selection=[
            ("regular", "Regular"),
            ("special_aerial", "Special / Aerial / Hot"),
            ("private", "Private (1-on-1)"),
        ],
        string="Kategori Kelas",
        required=True,
        default="regular",
        tracking=True,
        help="Digunakan untuk memvalidasi paket Class Pass yang diizinkan.",
    )
    level = fields.Selection(
        selection=[
            ("all", "All Levels"),
            ("beginner", "Beginner"),
            ("intermediate", "Intermediate"),
            ("advanced", "Advanced"),
        ],
        string="Level Kesulitan",
        default="all",
        required=True,
    )
    duration_minutes = fields.Integer(
        string="Durasi Default (Menit)",
        default=60,
        required=True,
        help="Durasi standar kelas dalam menit (misal: 60, 75, atau 90 menit).",
    )
    minimum_quorum = fields.Integer(
        string="Kuorum Peserta Minimal",
        default=2,
        help="Jumlah peserta minimal agar sesi kelas berjalan optimal.",
    )
    base_session_fee = fields.Float(
        string="Tarif Dasar Mengajar / Sesi",
        default=150000.0,
        tracking=True,
        help="Fee dasar per sesi untuk instruktur sebelum bonus headcount (PRD 3.2.D).",
    )
    required_equipment = fields.Char(
        string="Peralatan Dibutuhkan",
        help="Contoh: Matras, 2 Yoga Blocks, Yoga Strap",
    )
    description = fields.Text(string="Deskripsi Kelas")
    color = fields.Integer(string="Warna Kalender", default=1)
    active = fields.Boolean(default=True, tracking=True)

    _sql_constraints = [
        (
            "check_duration_positive",
            "CHECK(duration_minutes > 0)",
            "Durasi kelas harus lebih dari 0 menit.",
        ),
        (
            "check_base_fee_non_negative",
            "CHECK(base_session_fee >= 0)",
            "Tarif dasar mengajar tidak boleh negatif.",
        ),
    ]
