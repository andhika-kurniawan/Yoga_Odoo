from odoo import fields, models


class YogaStudioRoom(models.Model):
    _name = "yoga.studio.room"
    _description = "Yoga Studio Room"
    _inherit = ["mail.thread", "mail.activity.mixin"]
    _order = "sequence, name"

    name = fields.Char(
        string="Nama Ruangan",
        required=True,
        tracking=True,
        help="Contoh: Main Shala Studio A, Aerial Room Studio B, Private Room C",
    )
    code = fields.Char(string="Kode Ruangan", copy=False)
    sequence = fields.Integer(default=10)
    room_type = fields.Selection(
        selection=[
            ("regular", "Regular Mat Studio"),
            ("aerial", "Aerial / Hammock Studio"),
            ("hot", "Hot Yoga Studio"),
            ("private", "Private 1-on-1 Room"),
        ],
        string="Tipe Ruangan",
        default="regular",
        required=True,
        tracking=True,
    )
    max_capacity = fields.Integer(
        string="Kapasitas Maksimal (Matras/Hammock)",
        required=True,
        default=20,
        tracking=True,
        help="Batas maksimal peserta per sesi untuk mencegah overbooking.",
    )
    equipment_notes = fields.Text(
        string="Catatan Perlengkapan",
        help="Daftar peralatan yang tersedia di ruangan (matras, bolster, hammock, balok, dll).",
    )
    active = fields.Boolean(default=True, tracking=True)

    _sql_constraints = [
        (
            "check_max_capacity_positive",
            "CHECK(max_capacity > 0)",
            "Kapasitas maksimal ruangan harus lebih dari 0.",
        ),
    ]
