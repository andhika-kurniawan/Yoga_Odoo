from odoo import fields, models


class ResConfigSettings(models.TransientModel):
    _inherit = "res.config.settings"

    yoga_cancellation_window_hours = fields.Float(
        string="Batas Pembatalan Gratis (Jam)",
        default=6.0,
        config_parameter="yoga_studio_management.cancellation_window_hours",
        help="Batas waktu pembatalan gratis sebelum kelas dimulai (default: 6 jam). Pembatalan di bawah batas ini dianggap Late Cancel dan memotong 1 kuota.",
    )
    yoga_hold_waitlist_credit = fields.Boolean(
        string="Tahan Kuota saat Waitlist",
        default=False,
        config_parameter="yoga_studio_management.hold_waitlist_credit",
        help="Jika aktif, member tetap harus memiliki kuota saat masuk waitlist. Secara default (PRD), waitlist tidak memotong kuota sampai dipromosikan.",
    )
