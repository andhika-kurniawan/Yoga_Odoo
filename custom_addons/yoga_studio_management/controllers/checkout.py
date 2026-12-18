import json
import logging
from urllib.parse import quote
from odoo import fields, http, _
from odoo.exceptions import UserError
from odoo.http import request

_logger = logging.getLogger(__name__)


class YogaCheckoutController(http.Controller):

    def _format_idr(self, amount):
        currency = request.env.company.currency_id
        if currency and currency.name == "IDR":
            return f"Rp {int(round(amount)):,}".replace(",", ".")
        return f"{currency.symbol or ''} {amount:,.0f}"

    def _format_dt(self, dt):
        if not dt:
            return "-"
        tz_dt = fields.Datetime.context_timestamp(request.env.user, dt)
        return tz_dt.strftime("%d %b %Y, %H:%M")

    def _format_per_session(self, pkg):
        credits = pkg.session_credits or 0
        if credits <= 1 or not pkg.list_price:
            return ""
        return self._format_idr(pkg.list_price / float(credits))

    def _get_studio_meta(self, partner):
        window_raw = request.env["ir.config_parameter"].sudo().get_param(
            "yoga_studio_management.cancellation_window_hours", "6.0"
        )
        try:
            window_hours = int(round(float(window_raw)))
        except (TypeError, ValueError):
            window_hours = 6

        studio_name = "KYM'S YOGA"
        if request.website and request.website.name and request.website.name != "My Website":
            studio_name = request.website.name

        active_passes = request.env["yoga.member.pass"].sudo().search([
            ("partner_id", "=", partner.id),
            ("state", "=", "active"),
        ])
        member_credits = sum(active_passes.mapped("remaining_credits"))
        return {
            "studio_name": studio_name,
            "cancellation_window_hours": window_hours,
            "member_credits": member_credits,
        }

    @http.route(["/yoga/checkout/<int:product_tmpl_id>"], type="http", auth="public", methods=["GET", "POST"], website=True, sitemap=False)
    def yoga_checkout_package(self, product_tmpl_id, **post):
        if request.env.user._is_public():
            return request.redirect(f"/yoga/login?redirect=/yoga/checkout/{product_tmpl_id}")

        pkg = request.env["product.template"].sudo().browse(product_tmpl_id)
        if not pkg.exists() or not pkg.is_yoga_pass or not pkg.sale_ok:
            return request.redirect("/packages")

        partner = request.env.user.partner_id
        error = None

        if request.httprequest.method == "POST":
            try:
                txn = request.env["yoga.payment.transaction"].sudo().create({
                    "partner_id": partner.id,
                    "product_tmpl_id": pkg.id,
                    "amount": pkg.list_price,
                })
                txn.action_initiate_gateway_charge()
                return request.redirect(f"/yoga/payment/{txn.id}")
            except UserError as err:
                error = str(err)
            except Exception as exc:
                _logger.exception("Checkout error for package %s: %s", pkg.id, exc)
                error = _("Gagal menginisiasi pembayaran QRIS. Silakan coba kembali.")

        meta = self._get_studio_meta(partner)
        values = {
            "pkg": pkg,
            "partner": partner,
            "error": error,
            "format_idr": self._format_idr,
            "format_per_session": self._format_per_session,
            "active_nav": "packages",
            **meta,
        }
        return request.render("yoga_studio_management.yoga_checkout_page", values)

    @http.route(["/yoga/payment/<int:txn_id>"], type="http", auth="public", methods=["GET"], website=True, sitemap=False)
    def yoga_payment_qris_page(self, txn_id, **kw):
        if request.env.user._is_public():
            return request.redirect(f"/yoga/login?redirect=/yoga/payment/{txn_id}")

        txn = request.env["yoga.payment.transaction"].sudo().browse(txn_id)
        partner = request.env.user.partner_id
        if not txn.exists() or txn.partner_id.id != partner.id:
            return request.redirect("/my/yoga")

        meta = self._get_studio_meta(partner)
        values = {
            "txn": txn,
            "pkg": txn.product_tmpl_id,
            "partner": partner,
            "format_idr": self._format_idr,
            "format_dt": self._format_dt,
            "active_nav": "packages",
            **meta,
        }
        return request.render("yoga_studio_management.yoga_payment_qris_page", values)

    @http.route(["/yoga/payment/status/<int:txn_id>"], type="http", auth="user", methods=["GET"], website=True, sitemap=False)
    def yoga_payment_status(self, txn_id, **kw):
        txn = request.env["yoga.payment.transaction"].sudo().browse(txn_id)
        if not txn.exists() or txn.partner_id.id != request.env.user.partner_id.id:
            return request.make_json_response({"error": "not_found"}, status=404)
        return request.make_json_response({
            "state": txn.state,
            "pass_code": txn.pass_id.name if txn.pass_id else None,
        })

    @http.route(["/yoga/payment/simulate/<int:txn_id>"], type="http", auth="user", methods=["POST"], website=True, sitemap=False)
    def yoga_payment_simulate(self, txn_id, **kw):
        txn = request.env["yoga.payment.transaction"].sudo().browse(txn_id)
        if not txn.exists() or txn.partner_id.id != request.env.user.partner_id.id:
            return request.redirect("/my/yoga")
        if txn.provider == "simulator" and txn.state == "pending":
            txn.action_simulate_paid()
        return request.redirect(f"/yoga/payment/{txn.id}")

    # =========================================================================
    # REST WEBHOOKS: MIDTRANS & XENDIT (No JSON-RPC wrapper)
    # =========================================================================
    @http.route(["/yoga/payment/webhook/midtrans"], type="http", auth="public", methods=["POST"], csrf=False, sitemap=False)
    def webhook_midtrans(self, **kw):
        try:
            payload = json.loads(request.httprequest.data.decode("utf-8") or "{}")
        except Exception:
            return request.make_json_response({"status": "invalid_json"}, status=400)

        order_id = payload.get("order_id")
        status_code = payload.get("status_code")
        gross_amount = payload.get("gross_amount")
        signature_key = payload.get("signature_key")
        tx_status = payload.get("transaction_status")
        fraud_status = payload.get("fraud_status", "accept")
        ext_id = payload.get("transaction_id")

        Txn = request.env["yoga.payment.transaction"].sudo()
        if not Txn.verify_midtrans_signature(order_id, status_code, gross_amount, signature_key):
            _logger.warning("Midtrans invalid signature for order %s", order_id)
            return request.make_json_response({"status": "invalid_signature"}, status=403)

        txn = Txn.search([("name", "=", order_id)], limit=1)
        if not txn:
            return request.make_json_response({"status": "order_not_found"}, status=404)

        if tx_status == "settlement" or (tx_status == "capture" and fraud_status == "accept"):
            txn.action_mark_paid(external_ref=ext_id)
        elif tx_status == "expire" and txn.state == "pending":
            txn.state = "expired"
        elif tx_status in ("cancel", "deny") and txn.state == "pending":
            txn.state = "cancelled" if tx_status == "cancel" else "failed"

        return request.make_json_response({"status": "ok"})

    @http.route(["/yoga/payment/webhook/xendit"], type="http", auth="public", methods=["POST"], csrf=False, sitemap=False)
    def webhook_xendit(self, **kw):
        token = request.httprequest.headers.get("x-callback-token")
        Txn = request.env["yoga.payment.transaction"].sudo()
        if not Txn.verify_xendit_token(token):
            _logger.warning("Xendit invalid callback token")
            return request.make_json_response({"status": "invalid_token"}, status=403)

        try:
            payload = json.loads(request.httprequest.data.decode("utf-8") or "{}")
        except Exception:
            return request.make_json_response({"status": "invalid_json"}, status=400)

        ext_order = payload.get("external_id") or payload.get("data", {}).get("external_id")
        status = payload.get("status") or payload.get("data", {}).get("status")
        ext_id = payload.get("id") or payload.get("data", {}).get("id")

        txn = Txn.search([("name", "=", ext_order)], limit=1)
        if not txn:
            return request.make_json_response({"status": "order_not_found"}, status=404)

        if status in ("PAID", "SETTLED", "SUCCEEDED", "COMPLETED"):
            txn.action_mark_paid(external_ref=ext_id)
        elif status == "EXPIRED" and txn.state == "pending":
            txn.state = "expired"

        return request.make_json_response({"status": "ok"})
