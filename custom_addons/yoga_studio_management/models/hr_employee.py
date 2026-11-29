from odoo import fields, models


class HrEmployee(models.Model):
    _inherit = "hr.employee"

    is_yoga_instructor = fields.Boolean(
        string="Instruktur Yoga",
        default=False,
        help="Centang jika karyawan/mitra ini adalah instruktur kelas yoga.",
    )
    yoga_instructor_level = fields.Selection(
        selection=[
            ("junior", "Junior Instructor"),
            ("senior", "Senior Instructor"),
            ("master", "Master Teacher"),
        ],
        string="Level Senioritas Instruktur",
        default="junior",
        help="Menentukan penyesuaian tarif mengajar per sesi (PRD 3.2.D).",
    )
    yoga_employment_type = fields.Selection(
        selection=[
            ("inhouse", "Tetap (Full-time / In-house)"),
            ("parttime", "Paruh Waktu (Part-time)"),
            ("freelance", "Mitra Lepas (Freelance)"),
        ],
        string="Status Instruktur",
        default="freelance",
    )
