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
    yoga_base_salary = fields.Float(
        string="Lapis 1: Gaji Pokok Bulanan",
        default=0.0,
        help="Isi Rp0 untuk instruktur freelance, atau nominal tetap bulanan untuk instruktur in-house (PRD 3.2.D.1).",
    )
    yoga_session_fee_multiplier = fields.Float(
        string="Pengali Fee Sesi (Senioritas)",
        default=1.0,
        help="Faktor pengali tarif dasar kelas berdasarkan senioritas (misal 1.0 = standar, 1.25 = senior +25%).",
    )
