from urllib.parse import quote
from odoo import fields, http, _
from odoo.exceptions import UserError, ValidationError
from odoo.http import request
from odoo.addons.portal.controllers.portal import CustomerPortal


ID_WEEKDAYS = ["Senin", "Selasa", "Rabu", "Kamis", "Jumat", "Sabtu", "Minggu"]
ID_MONTHS = ["", "Jan", "Feb", "Mar", "Apr", "Mei", "Jun", "Jul", "Agu", "Sep", "Okt", "Nov", "Des"]

PASS_STATE_LABELS = {
    "draft": "Belum Aktif",
    "active": "Aktif",
    "frozen": "Sedang Cuti",
    "depleted": "Habis",
    "expired": "Kedaluwarsa",
    "cancelled": "Dibatalkan",
}

BOOKING_STATE_LABELS = {
    "booked": "Terdaftar",
    "waitlisted": "Antrean Waitlist",
    "attended": "Hadir",
    "cancelled": "Dibatalkan",
    "late_cancelled": "Batal Terlambat",
    "no_show": "Tidak Hadir",
}

CLASS_LEVEL_LABELS = {
    "all": "Semua Level",
    "beginner": "Pemula",
    "intermediate": "Menengah",
    "advanced": "Lanjutan",
}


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
        active_passes = passes.filtered(lambda p: p.state == "active" and p.remaining_credits > 0)
        total_credits = sum(passes.filtered(lambda p: p.state == "active").mapped("remaining_credits"))
        nearest_expiry = active_passes[0].expiry_date if active_passes else False

        upcoming_sessions = request.env["yoga.class.session"].sudo().search(
            [
                ("state", "in", ("open", "full")),
                ("start_datetime", ">=", now),
            ],
            order="start_datetime asc",
            limit=18,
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

        def format_dt(dt):
            if not dt:
                return "-"
            tz_dt = fields.Datetime.context_timestamp(request.env.user, dt)
            return f"{ID_WEEKDAYS[tz_dt.weekday()][:3]}, {tz_dt.day} {ID_MONTHS[tz_dt.month]} · {tz_dt.strftime('%H:%M')}"

        def format_time(dt):
            if not dt:
                return "-"
            tz_dt = fields.Datetime.context_timestamp(request.env.user, dt)
            return tz_dt.strftime("%H:%M")

        def format_day(dt):
            if not dt:
                return "-"
            tz_dt = fields.Datetime.context_timestamp(request.env.user, dt)
            return f"{ID_WEEKDAYS[tz_dt.weekday()][:3]}, {tz_dt.day} {ID_MONTHS[tz_dt.month]}"

        def format_date_id(d):
            if not d:
                return "-"
            d_obj = fields.Date.to_date(d)
            return f"{d_obj.day} {ID_MONTHS[d_obj.month]} {d_obj.year}"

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

        values = self._prepare_portal_layout_values()
        values.update({
            "page_name": "yoga_portal",
            "studio_name": studio_name,
            "partner": partner,
            "passes": passes,
            "total_credits": total_credits,
            "nearest_expiry": nearest_expiry,
            "active_booking_count": len(booked_session_map),
            "cancellation_window_hours": window_hours,
            "upcoming_sessions": upcoming_sessions,
            "my_bookings": my_bookings,
            "booked_session_map": booked_session_map,
            "yoga_msg": kw.get("yoga_msg"),
            "yoga_err": kw.get("yoga_err"),
            "format_dt": format_dt,
            "format_time": format_time,
            "format_day": format_day,
            "format_date_id": format_date_id,
            "pass_state_label": lambda s: PASS_STATE_LABELS.get(s, s),
            "booking_state_label": lambda s: BOOKING_STATE_LABELS.get(s, s),
            "level_label": lambda s: CLASS_LEVEL_LABELS.get(s, "Semua Level"),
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
                msg = _("Kelas sedang penuh. Anda masuk daftar tunggu dengan kode %s.") % booking.name
            else:
                msg = _("Booking berhasil tercatat dengan kode tiket %s.") % booking.name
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
                msg = _("Pembatalan dilakukan kurang dari batas waktu gratis, 1 kuota sesi terpotong.")
            else:
                msg = _("Booking berhasil dibatalkan dan 1 kuota sesi telah dikembalikan ke dompet Anda.")
            return request.redirect(f"/my/yoga?yoga_msg={quote(str(msg))}")
        except (UserError, ValidationError) as err:
            return request.redirect(f"/my/yoga?yoga_err={quote(str(err))}")
