import json
import logging
import requests
from odoo import api, fields, models, _

_logger = logging.getLogger(__name__)


class YogaWhatsappTemplate(models.Model):
    _name = "yoga.whatsapp.template"
    _description = "Yoga WhatsApp Notification Template"
    _order = "code asc"

    code = fields.Char(
        string="Kode Trigger",
        required=True,
        help="Kode trigger standar PRD 5.3, misal WA-01 s/d WA-07.",
    )
    name = fields.Char(string="Nama Notifikasi", required=True)
    body_template = fields.Text(
        string="Template Pesan",
        required=True,
        help="Gunakan placeholder seperti {{member_name}}, {{class_name}}, {{class_datetime}}, dll.",
    )
    active = fields.Boolean(default=True)

    _sql_constraints = [
        ("unique_wa_template_code", "UNIQUE(code)", "Kode template WhatsApp harus unik."),
    ]

    def render_message(self, variables):
        self.ensure_one()
        text = self.body_template or ""
        for key, val in (variables or {}).items():
            placeholder = "{{" + str(key) + "}}"
            text = text.replace(placeholder, str(val if val is not None else ""))
        return text


class YogaWhatsappLog(models.Model):
    _name = "yoga.whatsapp.log"
    _description = "Yoga WhatsApp Notification Log"
    _order = "create_date desc, id desc"

    name = fields.Char(string="Trigger", required=True, readonly=True)
    partner_id = fields.Many2one(
        comodel_name="res.partner",
        string="Member",
        ondelete="set null",
        readonly=True,
    )
    phone_number = fields.Char(string="No. WhatsApp Tujuan", required=True, readonly=True)
    message_body = fields.Text(string="Isi Pesan", required=True, readonly=True)
    provider = fields.Char(string="Provider", readonly=True)
    state = fields.Selection(
        selection=[
            ("simulated", "Simulated (Sandbox)"),
            ("sent", "Sent"),
            ("failed", "Failed"),
        ],
        string="Status Kirim",
        default="simulated",
        required=True,
        readonly=True,
    )
    response_text = fields.Text(string="Respons API / Error", readonly=True)
    sent_datetime = fields.Datetime(string="Waktu Kirim", default=fields.Datetime.now, readonly=True)

    @api.model
    def _normalize_phone(self, raw_phone):
        if not raw_phone:
            return ""
        digits = "".join(ch for ch in str(raw_phone) if ch.isdigit())
        if digits.startswith("0"):
            digits = "62" + digits[1:]
        return digits

    @api.model
    def send_trigger_message(self, trigger_code, partner, variables=None):
        """
        Mengirim pesan WhatsApp sesuai kode trigger (WA-01 s/d WA-07)
        dan mencatat hasilnya ke dalam tabel log tanpa memblokir transaksi utama.
        """
        template = self.env["yoga.whatsapp.template"].sudo().search(
            [("code", "=", trigger_code), ("active", "=", True)], limit=1
        )
        if not template or not partner:
            return False

        raw_phone = partner.mobile or partner.phone
        phone = self._normalize_phone(raw_phone)
        if not phone:
            return False

        params = self.env["ir.config_parameter"].sudo()
        vars_dict = dict(variables or {})
        vars_dict.setdefault("member_name", partner.name or "")
        vars_dict.setdefault("portal_url", params.get_param("yoga_studio_management.portal_url", "http://localhost:8069"))
        vars_dict.setdefault("schedule_url", params.get_param("yoga_studio_management.portal_url", "http://localhost:8069"))
        vars_dict.setdefault("renewal_promo_link", params.get_param("yoga_studio_management.portal_url", "http://localhost:8069"))

        message_body = template.render_message(vars_dict)
        wa_enabled = params.get_param("yoga_studio_management.wa_enabled", "False") == "True"
        provider = params.get_param("yoga_studio_management.wa_provider", "fonnte")
        api_url = params.get_param("yoga_studio_management.wa_api_url", "")
        api_token = params.get_param("yoga_studio_management.wa_api_token", "")

        log_vals = {
            "name": f"{trigger_code} - {template.name}",
            "partner_id": partner.id,
            "phone_number": phone,
            "message_body": message_body,
            "provider": provider if wa_enabled else "sandbox",
            "state": "simulated",
            "response_text": "WhatsApp integration disabled (logged in Sandbox mode).",
        }

        if wa_enabled and api_url:
            res_state, res_text = self._dispatch_http(provider, api_url, api_token, phone, message_body)
            log_vals["state"] = res_state
            log_vals["response_text"] = res_text

        return self.sudo().create(log_vals)

    @api.model
    def _dispatch_http(self, provider, api_url, api_token, phone, message_body):
        try:
            headers = {"Content-Type": "application/json"}
            if provider == "fonnte":
                headers["Authorization"] = api_token or ""
                payload = {"target": phone, "message": message_body}
            elif provider == "meta_cloud":
                headers["Authorization"] = f"Bearer {api_token or ''}"
                payload = {
                    "messaging_product": "whatsapp",
                    "to": phone,
                    "type": "text",
                    "text": {"body": message_body},
                }
            else:
                if api_token:
                    headers["Authorization"] = f"Bearer {api_token}"
                payload = {"phone": phone, "message": message_body}

            resp = requests.post(api_url, headers=headers, data=json.dumps(payload), timeout=5)
            if 200 <= resp.status_code < 300:
                return "sent", resp.text[:1000]
            return "failed", f"HTTP {resp.status_code}: {resp.text[:1000]}"
        except Exception as exc:
            _logger.warning("WhatsApp dispatch failed for %s: %s", phone, exc)
            return "failed", str(exc)

    def action_retry_send(self):
        params = self.env["ir.config_parameter"].sudo()
        wa_enabled = params.get_param("yoga_studio_management.wa_enabled", "False") == "True"
        provider = params.get_param("yoga_studio_management.wa_provider", "fonnte")
        api_url = params.get_param("yoga_studio_management.wa_api_url", "")
        api_token = params.get_param("yoga_studio_management.wa_api_token", "")
        for rec in self:
            if not (wa_enabled and api_url):
                continue
            res_state, res_text = self._dispatch_http(provider, api_url, api_token, rec.phone_number, rec.message_body)
            rec.sudo().write({
                "state": res_state,
                "provider": provider,
                "response_text": res_text,
                "sent_datetime": fields.Datetime.now(),
            })
