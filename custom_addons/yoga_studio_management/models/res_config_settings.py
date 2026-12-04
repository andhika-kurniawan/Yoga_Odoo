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

    # Commission Parameters (PRD 3.2.D)
    yoga_commission_include_noshow = fields.Boolean(
        string="Hitung Late Cancel & No-Show ke Headcount Komisi",
        default=False,
        config_parameter="yoga_studio_management.commission_include_noshow",
        help="Jika aktif, peserta Late Cancel/No-Show yang kuotanya hangus ikut dihitung dalam bonus jumlah peserta instruktur.",
    )
    yoga_commission_pay_below_quorum = fields.Boolean(
        string="Bayar Penuh Jika Peserta di Bawah Kuorum Minimal",
        default=True,
        config_parameter="yoga_studio_management.commission_pay_below_quorum",
        help="Jika tidak dicentang dan peserta hadir di bawah kuorum minimal kelas, fee sesi dibayar proporsional.",
    )

    # WhatsApp Integration Parameters (PRD 5.3)
    yoga_wa_enabled = fields.Boolean(
        string="Aktifkan Integrasi WhatsApp",
        default=False,
        config_parameter="yoga_studio_management.wa_enabled",
        help="Jika tidak aktif, pesan tetap dicatat di WhatsApp Log dengan status 'Simulated' untuk keperluan testing.",
    )
    yoga_wa_provider = fields.Selection(
        selection=[
            ("fonnte", "Fonnte REST API"),
            ("wati", "Wati API"),
            ("meta_cloud", "Meta WhatsApp Cloud API"),
            ("custom_webhook", "Custom JSON Webhook"),
        ],
        string="Provider WhatsApp Gateway",
        default="fonnte",
        config_parameter="yoga_studio_management.wa_provider",
    )
    yoga_wa_api_url = fields.Char(
        string="WhatsApp API Endpoint URL",
        config_parameter="yoga_studio_management.wa_api_url",
        help="Contoh: https://api.fonnte.com/send atau URL Graph API Meta.",
    )
    yoga_wa_api_token = fields.Char(
        string="WhatsApp API Token / Secret",
        config_parameter="yoga_studio_management.wa_api_token",
    )
    yoga_portal_url = fields.Char(
        string="URL Portal Member",
        default="http://localhost:8069",
        config_parameter="yoga_studio_management.portal_url",
        help="Tautan yang dikirimkan dalam template pesan WhatsApp.",
    )
