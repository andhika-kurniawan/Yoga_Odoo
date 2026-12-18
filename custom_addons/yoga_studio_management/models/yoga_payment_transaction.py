import base64
from datetime import timedelta
import hashlib
import hmac
import json
import logging
import requests
from odoo import api, fields, models, _
from odoo.exceptions import UserError

_logger = logging.getLogger(__name__)


class YogaPaymentTransaction(models.Model):
    _name = "yoga.payment.transaction"
    _description = "Yoga Online QRIS Payment Transaction"
    _inherit = ["mail.thread", "mail.activity.mixin"]
    _order = "create_date desc, id desc"

    name = fields.Char(
        string="No. Transaksi (Order ID)",
        required=True,
        copy=False,
        readonly=True,
        default=lambda self: _("New"),
        tracking=True,
        index=True,
    )
    partner_id = fields.Many2one(
        comodel_name="res.partner",
        string="Member",
        required=True,
        tracking=True,
        index=True,
    )
    product_tmpl_id = fields.Many2one(
        comodel_name="product.template",
        string="Paket Class Pass",
        required=True,
        domain="[('is_yoga_pass', '=', True)]",
    )
    product_id = fields.Many2one(
        comodel_name="product.product",
        string="Varian Produk",
        compute="_compute_product_id",
        store=True,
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
    amount = fields.Monetary(
        string="Nominal Tagihan",
        currency_field="currency_id",
        required=True,
        tracking=True,
    )
    provider = fields.Selection(
        selection=[
            ("simulator", "QRIS Sandbox Simulator (Lokal)"),
            ("midtrans_qris", "Midtrans QRIS"),
            ("xendit_invoice", "Xendit QRIS / Invoice"),
        ],
        string="Payment Gateway",
        required=True,
        default="simulator",
        tracking=True,
    )
    state = fields.Selection(
        selection=[
            ("pending", "Menunggu Pembayaran"),
            ("paid", "Lunas (Paid)"),
            ("expired", "Kedaluwarsa"),
            ("failed", "Gagal"),
            ("cancelled", "Dibatalkan"),
        ],
        string="Status Pembayaran",
        default="pending",
        required=True,
        tracking=True,
        index=True,
    )
    qris_string = fields.Text(string="QRIS Payload String", copy=False)
    payment_url = fields.Char(string="Payment Redirect URL", copy=False)
    external_ref = fields.Char(string="Gateway Transaction ID", copy=False, index=True)
    expiry_datetime = fields.Datetime(string="Batas Waktu Bayar", copy=False)
    paid_datetime = fields.Datetime(string="Waktu Lunas", copy=False, tracking=True)
    pass_id = fields.Many2one(
        comodel_name="yoga.member.pass",
        string="Class Pass Terbit",
        readonly=True,
        copy=False,
    )
    invoice_id = fields.Many2one(
        comodel_name="account.move",
        string="Customer Invoice",
        readonly=True,
        copy=False,
    )
    move_id = fields.Many2one(
        comodel_name="account.move",
        string="Jurnal Penerimaan QRIS",
        readonly=True,
        copy=False,
    )
    raw_response = fields.Text(string="Log Respons Gateway", copy=False)

    @api.depends("product_tmpl_id")
    def _compute_product_id(self):
        for rec in self:
            rec.product_id = rec.product_tmpl_id.product_variant_id

    @api.model_create_multi
    def create(self, vals_list):
        for vals in vals_list:
            if vals.get("name", _("New")) == _("New"):
                vals["name"] = self.env["ir.sequence"].next_by_code("yoga.payment.transaction") or _("New")
        return super().create(vals_list)

    def action_initiate_gateway_charge(self):
        """Menghubungi Midtrans/Xendit atau Sandbox Simulator untuk membuat kode QRIS."""
        self.ensure_one()
        params = self.env["ir.config_parameter"].sudo()
        provider = params.get_param("yoga_studio_management.pg_provider", "simulator")
        is_prod = params.get_param("yoga_studio_management.pg_is_production", "False") == "True"
        portal_base = params.get_param("yoga_studio_management.portal_url", "http://localhost:8069").rstrip("/")

        self.provider = provider
        self.expiry_datetime = fields.Datetime.now() + timedelta(minutes=15)

        if provider == "midtrans_qris":
            server_key = params.get_param("yoga_studio_management.pg_midtrans_server_key", "")
            if not server_key:
                raise UserError(_("Server Key Midtrans belum diisi di Settings → Yoga Studio."))
            endpoint = (
                "https://api.midtrans.com/v2/charge"
                if is_prod
                else "https://api.sandbox.midtrans.com/v2/charge"
            )
            auth_b64 = base64.b64encode(f"{server_key}:".encode("utf-8")).decode("ascii")
            payload = {
                "payment_type": "qris",
                "transaction_details": {
                    "order_id": self.name,
                    "gross_amount": int(round(self.amount)),
                },
                "customer_details": {
                    "first_name": self.partner_id.name or "Member",
                    "email": self.partner_id.email or "member@suryashala.id",
                    "phone": self.partner_id.mobile or self.partner_id.phone or "",
                },
                "item_details": [
                    {
                        "id": str(self.product_tmpl_id.id),
                        "price": int(round(self.amount)),
                        "quantity": 1,
                        "name": (self.product_tmpl_id.name or "Yoga Pass")[:50],
                    }
                ],
                "custom_expiry": {"expiry_duration": 15, "unit": "minute"},
            }
            resp = requests.post(
                endpoint,
                headers={
                    "Accept": "application/json",
                    "Content-Type": "application/json",
                    "Authorization": f"Basic {auth_b64}",
                },
                data=json.dumps(payload),
                timeout=12,
            )
            data = resp.json() if resp.content else {}
            self.raw_response = json.dumps(data, indent=2)
            if resp.status_code not in (200, 201) or data.get("status_code") not in ("200", "201"):
                self.state = "failed"
                raise UserError(_("Gagal membuat QRIS Midtrans: %s") % data.get("status_message", resp.text))

            qr_str = data.get("qr_string")
            qr_url = False
            for act in data.get("actions", []):
                if act.get("name") == "generate-qr-code":
                    qr_url = act.get("url")
            self.write({
                "qris_string": qr_str or qr_url,
                "payment_url": qr_url,
                "external_ref": data.get("transaction_id"),
            })

        elif provider == "xendit_invoice":
            secret_key = params.get_param("yoga_studio_management.pg_xendit_secret_key", "")
            if not secret_key:
                raise UserError(_("Secret Key Xendit belum diisi di Settings → Yoga Studio."))
            auth_b64 = base64.b64encode(f"{secret_key}:".encode("utf-8")).decode("ascii")
            payload = {
                "external_id": self.name,
                "amount": int(round(self.amount)),
                "payer_email": self.partner_id.email or "member@suryashala.id",
                "description": f"Pembelian {self.product_tmpl_id.name} ({self.name})",
                "invoice_duration": 900,
                "currency": "IDR",
                "payment_methods": ["QRIS"],
                "success_redirect_url": f"{portal_base}/yoga/payment/{self.id}",
                "failure_redirect_url": f"{portal_base}/yoga/payment/{self.id}",
            }
            resp = requests.post(
                "https://api.xendit.co/v2/invoices",
                headers={
                    "Content-Type": "application/json",
                    "Authorization": f"Basic {auth_b64}",
                },
                data=json.dumps(payload),
                timeout=12,
            )
            data = resp.json() if resp.content else {}
            self.raw_response = json.dumps(data, indent=2)
            if resp.status_code not in (200, 201):
                self.state = "failed"
                raise UserError(_("Gagal membuat Invoice Xendit: %s") % data.get("message", resp.text))

            inv_url = data.get("invoice_url")
            self.write({
                "qris_string": inv_url,
                "payment_url": inv_url,
                "external_ref": data.get("id"),
            })

        else:
            # Sandbox Simulator Lokal (langsung siap diuji di localhost tanpa API key merchant)
            amt_str = str(int(round(self.amount)))
            sim_qris = (
                f"00020101021226590014ID.CO.SURYASHALA0215{self.name}"
                f"52047997530336054{len(amt_str):02d}{amt_str}5802ID"
                f"5919SURYA SHALA JAKARTA6007JAKARTA6304SIMU"
            )
            self.write({
                "qris_string": sim_qris,
                "external_ref": f"SIM-{self.name}",
                "raw_response": json.dumps({"mode": "simulator", "order_id": self.name, "amount": amt_str}),
            })

    def action_mark_paid(self, external_ref=None):
        """
        Idempoten dengan Row-Level Locking:
        Menandai transaksi Lunas & otomatis menerbitkan serta mengaktifkan Yoga Member Pass.
        """
        YogaPass = self.env["yoga.member.pass"].sudo()
        today = fields.Date.context_today(self)

        for rec in self:
            self.env.cr.execute("SELECT id FROM yoga_payment_transaction WHERE id = %s FOR UPDATE", [rec.id])
            rec.invalidate_recordset(["state", "pass_id"])

            if rec.state == "paid" and rec.pass_id:
                continue

            if not rec.partner_id.is_yoga_member:
                rec.partner_id.sudo().write({"is_yoga_member": True})

            tmpl = rec.product_tmpl_id
            product = rec.product_id or tmpl.product_variant_id
            validity = tmpl.validity_days or 60

            new_pass = YogaPass.create({
                "partner_id": rec.partner_id.id,
                "product_id": product.id,
                "total_credits": tmpl.session_credits or 1,
                "validity_days": validity,
                "start_date": today,
                "expiry_date": today + timedelta(days=validity),
                "purchase_price": rec.amount,
                "allowed_class_type_ids": [(6, 0, tmpl.allowed_class_type_ids.ids)],
            })
            new_pass.message_post(body=_("Diterbitkan otomatis dari Checkout QRIS %s.") % rec.name)

            if tmpl.activation_rule == "immediate":
                new_pass.action_activate()

            # 1. Buat Customer Invoice Otomatis & Tandai Lunas (Auto-Invoice & Auto-Paid)
            invoice, receipt_move = rec._create_paid_qris_invoice(new_pass, today)

            vals = {
                "state": "paid",
                "paid_datetime": fields.Datetime.now(),
                "pass_id": new_pass.id,
                "invoice_id": invoice.id if invoice else False,
                "move_id": receipt_move.id if receipt_move else False,
            }
            if external_ref:
                vals["external_ref"] = external_ref
            rec.write(vals)
            msg = _("Pembayaran QRIS lunas. Dompet kuota %s (%s sesi) telah diterbitkan otomatis.") % (
                new_pass.name,
                new_pass.total_credits,
            )
            if invoice:
                msg += _(" Invoice %s berstatus %s.") % (invoice.name, invoice.payment_state)
            rec.message_post(body=msg)

    def _create_paid_qris_invoice(self, new_pass, today):
        """
        Membuat Customer Invoice (out_invoice), mem-postingnya, dan langsung
        mencatat pelunasan via account.payment.register.
        """
        self.ensure_one()
        invoice = self.env["account.move"]
        receipt_move = self.env["account.move"]
        if self.amount <= 0:
            return invoice, receipt_move

        company = self.company_id or self.env.company
        Journal = self.env["account.journal"].sudo()
        sale_journal = Journal.search([("company_id", "=", company.id), ("type", "=", "sale")], limit=1)
        bank_journal = Journal.search(
            [("company_id", "=", company.id), ("type", "in", ("bank", "cash"))],
            order="type asc, id asc",
            limit=1,
        )
        cfg = new_pass._get_deferred_revenue_config()
        product = self.product_id or self.product_tmpl_id.product_variant_id

        if sale_journal and product:
            try:
                with self.env.cr.savepoint():
                    line_vals = {
                        "product_id": product.id,
                        "name": f"{self.product_tmpl_id.name} ({new_pass.name})",
                        "quantity": 1.0,
                        "price_unit": self.amount,
                        "tax_ids": [(5, 0, 0)],
                    }
                    if cfg and cfg.get("liability_acc"):
                        line_vals["account_id"] = cfg["liability_acc"].id

                    invoice = (
                        self.env["account.move"]
                        .sudo()
                        .with_context(skip_yoga_pass_generation=True)
                        .create({
                            "move_type": "out_invoice",
                            "partner_id": self.partner_id.id,
                            "journal_id": sale_journal.id,
                            "company_id": company.id,
                            "invoice_date": today,
                            "ref": self.name,
                            "yoga_pass_id": new_pass.id,
                            "invoice_line_ids": [(0, 0, line_vals)],
                        })
                    )
                    invoice.action_post()
                    if invoice.invoice_line_ids:
                        new_pass.invoice_line_id = invoice.invoice_line_ids[0].id

                    if bank_journal and invoice.amount_residual > 0:
                        self.env["account.payment.register"].sudo().with_context(
                            active_model="account.move", active_ids=[invoice.id]
                        ).create({
                            "payment_date": today,
                            "journal_id": bank_journal.id,
                            "amount": invoice.amount_residual,
                        })._create_payments()
                    return invoice, receipt_move
            except Exception as exc:
                _logger.warning("Auto-Invoice QRIS gagal dibuat untuk %s: %s", self.name, exc)
                invoice = self.env["account.move"]

        # Fallback: jika belum ada Sales Journal, tetap catat jurnal Deferred Revenue jika aktif
        if cfg and cfg.get("journal") and cfg.get("clearing_acc") and cfg.get("liability_acc"):
            label = _("Penerimaan Paket QRIS %s (%s)") % (self.name, new_pass.name)
            receipt_move = self.env["account.move"].sudo().create({
                "move_type": "entry",
                "journal_id": cfg["journal"].id,
                "date": today,
                "ref": label,
                "yoga_pass_id": new_pass.id,
                "line_ids": [
                    (0, 0, {
                        "account_id": cfg["clearing_acc"].id,
                        "partner_id": self.partner_id.id,
                        "name": label,
                        "debit": self.amount,
                        "credit": 0.0,
                    }),
                    (0, 0, {
                        "account_id": cfg["liability_acc"].id,
                        "partner_id": self.partner_id.id,
                        "name": label,
                        "debit": 0.0,
                        "credit": self.amount,
                    }),
                ],
            })
            receipt_move.action_post()
        return invoice, receipt_move

    def action_simulate_paid(self):
        """Khusus pengujian Sandbox Simulator di Backend maupun Portal."""
        for rec in self:
            if rec.state != "pending":
                raise UserError(_("Hanya transaksi berstatus Menunggu Pembayaran yang dapat disimulasikan."))
            if rec.provider != "simulator":
                raise UserError(_("Simulasi manual hanya tersedia saat Payment Gateway diset ke Sandbox Simulator."))
            rec.action_mark_paid()

    @api.model
    def verify_midtrans_signature(self, order_id, status_code, gross_amount, signature_key):
        server_key = self.env["ir.config_parameter"].sudo().get_param(
            "yoga_studio_management.pg_midtrans_server_key", ""
        )
        if not server_key or not signature_key:
            return False
        raw = f"{order_id}{status_code}{gross_amount}{server_key}"
        expected = hashlib.sha512(raw.encode("utf-8")).hexdigest()
        return hmac.compare_digest(expected.lower(), str(signature_key).lower())

    @api.model
    def verify_xendit_token(self, callback_token):
        expected = self.env["ir.config_parameter"].sudo().get_param(
            "yoga_studio_management.pg_xendit_callback_token", ""
        )
        if not expected or not callback_token:
            return False
        return hmac.compare_digest(str(expected), str(callback_token))
