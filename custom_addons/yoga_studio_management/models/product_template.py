from odoo import api, fields, models


class ProductTemplate(models.Model):
    _inherit = "product.template"

    is_yoga_pass = fields.Boolean(
        string="Paket Kelas Yoga",
        default=False,
        help="Centang jika produk ini merupakan paket kuota sesi yoga (Class Pass).",
    )
    session_credits = fields.Integer(
        string="Jumlah Kuota Sesi",
        default=10,
        help="Jumlah sesi pertemuan dalam paket ini (misal: 1, 5, 10, 20 sesi).",
    )
    validity_days = fields.Integer(
        string="Masa Aktif (Hari)",
        default=60,
        help="Masa berlaku paket dalam hitungan hari sejak diaktifkan.",
    )
    activation_rule = fields.Selection(
        selection=[
            ("immediate", "Saat Pembelian Lunas"),
            ("first_booking", "Saat Booking / Hadir Kelas Pertama"),
        ],
        string="Aturan Aktivasi",
        default="immediate",
        help="Menentukan kapan masa aktif paket mulai dihitung.",
    )
    allowed_class_type_ids = fields.Many2many(
        comodel_name="yoga.class.type",
        relation="product_template_yoga_class_type_rel",
        column1="product_tmpl_id",
        column2="class_type_id",
        string="Akses Jenis Kelas",
        help="Pilih jenis kelas yang boleh diakses. Kosongkan jika paket ini All-Access (bisa semua kelas).",
    )
    max_freeze_days = fields.Integer(
        string="Maks. Hari Cuti (Freeze)",
        default=14,
        help="Batas maksimal total hari pembekuan/cuti paket yang diizinkan.",
    )
    max_freeze_count = fields.Integer(
        string="Maks. Frekuensi Cuti",
        default=1,
        help="Berapa kali paket ini boleh dibekukan/cuti oleh member.",
    )

    @api.onchange("is_yoga_pass")
    def _onchange_is_yoga_pass(self):
        if self.is_yoga_pass:
            self.type = "service"
            self.available_in_pos = True
