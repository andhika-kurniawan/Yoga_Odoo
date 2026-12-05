from urllib.parse import quote
from odoo import fields, http, _
from odoo.exceptions import UserError, ValidationError
from odoo.http import request
from odoo.addons.portal.controllers.portal import CustomerPortal


class YogaCustomerPortal(CustomerPortal):

    def _prepare_home_portal_values(self, counters):
        values = super()._prepare_home_portal_values(counters)
        partner = request.env.user.partner_id
        if "yoga_booking_count" in counters:
            values["yoga_booking_count"] = request.env["yoga.class.booking"].sudo().search_count([
                ("partner_id", "=", partner.id),
                ("state", "in", ("booked", "waitlisted")),
            ])
        return values

    @http.route(["/my/yoga"], type="http", auth="public", website=True)
    def portal_my_yoga(self, **kw):
        if request.env.user._is_public():
            return request.redirect("/yoga/login?redirect=/my/yoga")
        partner = request.env.user.partner_id
        now = fields.Datetime.now()

        passes = request.env["yoga.member.pass"].sudo().search(
            [("partner_id", "=", partner.id), ("state", "in", ("active", "draft", "frozen"))],
            order="expiry_date asc, id asc",
        )
        total_credits = sum(passes.filtered(lambda p: p.state == "active").mapped("remaining_credits"))

        upcoming_sessions = request.env["yoga.class.session"].sudo().search(
            [
                ("state", "in", ("open", "full")),
                ("start_datetime", ">=", now),
            ],
            order="start_datetime asc",
            limit=30,
        )

        my_bookings = request.env["yoga.class.booking"].sudo().search(
            [
                ("partner_id", "=", partner.id),
                ("state", "in", ("booked", "waitlisted", "attended")),
            ],
            order="session_start desc, id desc",
            limit=20,
        )
        booked_session_map = {
            b.session_id.id: b for b in my_bookings if b.state in ("booked", "waitlisted")
        }

        values = self._prepare_portal_layout_values()
        values.update({
            "page_name": "yoga_portal",
            "partner": partner,
            "passes": passes,
            "total_credits": total_credits,
            "upcoming_sessions": upcoming_sessions,
            "my_bookings": my_bookings,
            "booked_session_map": booked_session_map,
            "yoga_msg": kw.get("yoga_msg"),
            "yoga_err": kw.get("yoga_err"),
            "format_dt": lambda dt: fields.Datetime.context_timestamp(
                request.env.user, dt
            ).strftime("%d %b %Y, %H:%M") if dt else "-",
        })
        return request.render("yoga_studio_management.portal_my_yoga_page", values)

    @http.route(["/my/yoga/book/<int:session_id>"], type="http", auth="user", methods=["POST"], website=True)
    def portal_yoga_book_session(self, session_id, **kw):
        partner = request.env.user.partner_id
        if not partner.is_yoga_member:
            partner.sudo().write({"is_yoga_member": True})
        try:
            booking = request.env["yoga.class.booking"].sudo().create({
                "session_id": session_id,
                "partner_id": partner.id,
            })
            if booking.state == "waitlisted":
                msg = _("Kelas penuh. Anda masuk daftar tunggu (Waitlist): %s") % booking.name
            else:
                msg = _("Booking berhasil! Kode tiket Anda: %s") % booking.name
            return request.redirect(f"/my/yoga?yoga_msg={quote(str(msg))}")
        except (UserError, ValidationError) as err:
            return request.redirect(f"/my/yoga?yoga_err={quote(str(err))}")

    @http.route(["/my/yoga/cancel/<int:booking_id>"], type="http", auth="user", methods=["POST"], website=True)
    def portal_yoga_cancel_booking(self, booking_id, **kw):
        partner = request.env.user.partner_id
        booking = request.env["yoga.class.booking"].sudo().browse(booking_id)
        if not booking.exists() or booking.partner_id.id != partner.id:
            return request.redirect(f"/my/yoga?yoga_err={quote('Booking tidak ditemukan.')}")
        try:
            booking.action_cancel_booking()
            if booking.state == "late_cancelled":
                msg = _("Pembatalan terlambat (< batas waktu): 1 kuota terpotong (Late Cancel).")
            else:
                msg = _("Booking berhasil dibatalkan. Kuota sesi Anda telah dikembalikan.")
            return request.redirect(f"/my/yoga?yoga_msg={quote(str(msg))}")
        except (UserError, ValidationError) as err:
            return request.redirect(f"/my/yoga?yoga_err={quote(str(err))}")
