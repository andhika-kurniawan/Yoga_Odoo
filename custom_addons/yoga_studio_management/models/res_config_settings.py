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

    # Payment Gateway QRIS (Fase 2 — PRD 6.2 & 7.2)
    yoga_pg_provider = fields.Selection(
        selection=[
            ("simulator", "QRIS Sandbox Simulator (Lokal)"),
            ("midtrans_qris", "Midtrans QRIS (Core API)"),
            ("xendit_invoice", "Xendit QRIS / Invoice API"),
        ],
        string="Payment Gateway QRIS",
        default="simulator",
        config_parameter="yoga_studio_management.pg_provider",
    )
    yoga_pg_is_production = fields.Boolean(
        string="Mode Production (Live Money)",
        default=False,
        config_parameter="yoga_studio_management.pg_is_production",
    )
    yoga_pg_midtrans_server_key = fields.Char(
        string="Midtrans Server Key",
        config_parameter="yoga_studio_management.pg_midtrans_server_key",
    )
    yoga_pg_xendit_secret_key = fields.Char(
        string="Xendit Secret API Key",
        config_parameter="yoga_studio_management.pg_xendit_secret_key",
    )
    yoga_pg_xendit_callback_token = fields.Char(
        string="Xendit Webhook Callback Token",
        config_parameter="yoga_studio_management.pg_xendit_callback_token",
    )

    # Deferred Revenue Accounting Automation (PRD 3.2.E.2 & Fase 2)
    yoga_deferred_revenue_enabled = fields.Boolean(
        string="Aktifkan Otomasi Jurnal Deferred Revenue",
        default=False,
        config_parameter="yoga_studio_management.deferred_revenue_enabled",
        help="Otomatis mencatat pengakuan pendapatan setiap 1 kuota dipakai hadir, hangus, atau kedaluwarsa (Breakage).",
    )
    yoga_deferred_journal_id = fields.Many2one(
        comodel_name="account.journal",
        string="Jurnal Memorial / Umum",
        domain="[('type', '=', 'general')]",
        config_parameter="yoga_studio_management.deferred_journal_id",
    )
    yoga_qris_clearing_account_id = fields.Many2one(
        comodel_name="account.account",
        string="Akun Kas / Clearing QRIS",
        domain="[('account_type', 'in', ('asset_cash', 'asset_current'))]",
        config_parameter="yoga_studio_management.qris_clearing_account_id",
    )
    yoga_deferred_liability_account_id = fields.Many2one(
        comodel_name="account.account",
        string="Akun Pendapatan Diterima di Muka (Liability)",
        domain="[('account_type', 'in', ('liability_current', 'liability_non_current'))]",
        config_parameter="yoga_studio_management.deferred_liability_account_id",
    )
    yoga_earned_revenue_account_id = fields.Many2one(
        comodel_name="account.account",
        string="Akun Pendapatan Kelas Yoga (Earned)",
        domain="[('account_type', 'in', ('income', 'income_other'))]",
        config_parameter="yoga_studio_management.earned_revenue_account_id",
    )
    yoga_breakage_revenue_account_id = fields.Many2one(
        comodel_name="account.account",
        string="Akun Pendapatan Breakage (Kedaluwarsa)",
        domain="[('account_type', 'in', ('income', 'income_other'))]",
        config_parameter="yoga_studio_management.breakage_revenue_account_id",
    )

    def action_setup_yoga_deferred_accounts(self):
        """Helper 1-klik untuk membuat & menghubungkan akun COA Deferred Revenue default."""
        self.ensure_one()
        company = self.env.company
        Account = self.env["account.account"].sudo()
        Journal = self.env["account.journal"].sudo()

        def _get_or_create_account(code, name, acc_type):
            acc = Account.search([("code", "=", code), ("company_ids", "in", [company.id])], limit=1)
            if not acc:
                acc = Account.create({
                    "code": code,
                    "name": name,
                    "account_type": acc_type,
                    "company_ids": [(4, company.id)],
                })
            return acc

        journal = self.yoga_deferred_journal_id or Journal.search(
            [("company_id", "=", company.id), ("type", "=", "general")], limit=1
        )
        if not journal:
            journal = Journal.create({
                "name": "Yoga Deferred Revenue",
                "code": "YDR",
                "type": "general",
                "company_id": company.id,
            })

        clearing_acc = self.yoga_qris_clearing_account_id or _get_or_create_account(
            "119001", "Kas / Clearing QRIS Yoga", "asset_current"
        )
        liability_acc = self.yoga_deferred_liability_account_id or _get_or_create_account(
            "219001", "Pendapatan Diterima di Muka (Yoga Pass)", "liability_current"
        )
        earned_acc = self.yoga_earned_revenue_account_id or _get_or_create_account(
            "419001", "Pendapatan Kelas Yoga (Earned Revenue)", "income"
        )
        breakage_acc = self.yoga_breakage_revenue_account_id or _get_or_create_account(
            "419002", "Pendapatan Kuota Kedaluwarsa (Breakage)", "income"
        )

        params = self.env["ir.config_parameter"].sudo()
        params.set_param("yoga_studio_management.deferred_revenue_enabled", "True")
        params.set_param("yoga_studio_management.deferred_journal_id", str(journal.id))
        params.set_param("yoga_studio_management.qris_clearing_account_id", str(clearing_acc.id))
        params.set_param("yoga_studio_management.deferred_liability_account_id", str(liability_acc.id))
        params.set_param("yoga_studio_management.earned_revenue_account_id", str(earned_acc.id))
        params.set_param("yoga_studio_management.breakage_revenue_account_id", str(breakage_acc.id))

        self.write({
            "yoga_deferred_revenue_enabled": True,
            "yoga_deferred_journal_id": journal.id,
            "yoga_qris_clearing_account_id": clearing_acc.id,
            "yoga_deferred_liability_account_id": liability_acc.id,
            "yoga_earned_revenue_account_id": earned_acc.id,
            "yoga_breakage_revenue_account_id": breakage_acc.id,
        })
        return {"type": "ir.actions.client", "tag": "reload"}
