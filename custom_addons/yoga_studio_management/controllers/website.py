from odoo import fields, http
from odoo.http import request
from odoo.addons.website.controllers.main import Website


ROOM_TYPE_LABELS = {
    "regular": "Studio Matras",
    "aerial": "Studio Aerial",
    "hot": "Hot Yoga",
    "private": "Ruang Privat",
}

CLASS_LEVEL_LABELS = {
    "all": "Semua Level",
    "beginner": "Pemula",
    "intermediate": "Menengah",
    "advanced": "Lanjutan",
}

CLASS_CATEGORY_LABELS = {
    "regular": "Regular",
    "special_aerial": "Special & Aerial",
    "private": "Private 1-on-1",
}

INSTRUCTOR_LEVEL_LABELS = {
    "junior": "Instruktur",
    "senior": "Instruktur Senior",
    "master": "Master Teacher",
}

ID_WEEKDAYS = ["Senin", "Selasa", "Rabu", "Kamis", "Jumat", "Sabtu", "Minggu"]
ID_MONTHS = ["", "Jan", "Feb", "Mar", "Apr", "Mei", "Jun", "Jul", "Agu", "Sep", "Okt", "Nov", "Des"]


class YogaStudioWebsite(Website):

    def _get_yoga_public_context(self, session_limit=6, category_filter=None, room_filter=None):
        now = fields.Datetime.now()
        session_domain = [
            ("state", "in", ("open", "full")),
            ("start_datetime", ">=", now),
        ]
        if category_filter and category_filter in CLASS_CATEGORY_LABELS:
            session_domain.append(("class_type_id.category", "=", category_filter))
        if room_filter:
            session_domain.append(("room_id", "=", room_filter))

        upcoming_sessions = request.env["yoga.class.session"].sudo().search(
            session_domain,
            order="start_datetime asc",
            limit=session_limit,
        )
        rooms = request.env["yoga.studio.room"].sudo().search(
            [("active", "=", True)],
            order="sequence asc, id asc",
        )
        packages = request.env["product.template"].sudo().search(
            [("is_yoga_pass", "=", True), ("sale_ok", "=", True)],
            order="list_price asc, id asc",
            limit=12,
        )
        instructors = request.env["hr.employee"].sudo().search(
            [("is_yoga_instructor", "=", True), ("active", "=", True)],
            order="name asc",
            limit=8,
        )
        class_types = request.env["yoga.class.type"].sudo().search(
            [("active", "=", True)],
            order="category asc, name asc",
        )
        currency = request.env.company.currency_id

        def format_dt(dt):
            if not dt:
                return "-"
            tz_dt = fields.Datetime.context_timestamp(request.env.user, dt)
            return f"{tz_dt.day} {ID_MONTHS[tz_dt.month]}, {tz_dt.strftime('%H:%M')}"

        def format_day(dt):
            if not dt:
                return "-"
            tz_dt = fields.Datetime.context_timestamp(request.env.user, dt)
            return f"{ID_WEEKDAYS[tz_dt.weekday()][:3]}, {tz_dt.day} {ID_MONTHS[tz_dt.month]}"

        def format_full_day(dt):
            if not dt:
                return "-"
            tz_dt = fields.Datetime.context_timestamp(request.env.user, dt)
            return f"{ID_WEEKDAYS[tz_dt.weekday()]}, {tz_dt.day} {ID_MONTHS[tz_dt.month]} {tz_dt.year}"

        def format_time(dt):
            if not dt:
                return "-"
            tz_dt = fields.Datetime.context_timestamp(request.env.user, dt)
            return tz_dt.strftime("%H:%M")

        def format_idr(amount):
            if currency and currency.name == "IDR":
                return f"Rp {int(round(amount)):,}".replace(",", ".")
            return f"{currency.symbol or ''} {amount:,.0f}"

        def format_per_session(pkg):
            credits = pkg.session_credits or 0
            if credits <= 1 or not pkg.list_price:
                return ""
            return format_idr(pkg.list_price / float(credits))

        dropin_packages = packages.filtered(lambda p: (p.session_credits or 0) <= 1)
        multi_packages = packages.filtered(lambda p: (p.session_credits or 0) > 1)
        multi_grid_class = "ys-pass-grid is-two-col" if len(multi_packages) in (2, 4) else "ys-pass-grid"

        unit_prices = [
            p.list_price / float(p.session_credits)
            for p in (dropin_packages or packages)
            if (p.session_credits or 0) >= 1 and p.list_price
        ]
        base_unit_price = max(unit_prices) if unit_prices else 0.0

        def format_savings_pct(pkg):
            credits = pkg.session_credits or 0
            if credits <= 1 or not pkg.list_price or not base_unit_price:
                return 0
            unit_price = pkg.list_price / float(credits)
            pct = int(round((1.0 - (unit_price / base_unit_price)) * 100.0))
            return pct if pct > 0 else 0

        # Group sessions by local calendar date for clean weekly scanning
        grouped_map = {}
        for sess in upcoming_sessions:
            tz_dt = fields.Datetime.context_timestamp(request.env.user, sess.start_datetime)
            date_key = tz_dt.strftime("%Y-%m-%d")
            if date_key not in grouped_map:
                grouped_map[date_key] = {
                    "date_key": date_key,
                    "day_label": format_full_day(sess.start_datetime),
                    "sessions": [],
                }
            grouped_map[date_key]["sessions"].append(sess)
        grouped_sessions = list(grouped_map.values())

        # Logged-in member booking & credit state for 1-click schedule actions
        is_logged_in = not request.env.user._is_public()
        booked_session_map = {}
        member_credits = 0
        if is_logged_in:
            partner = request.env.user.partner_id
            active_bookings = request.env["yoga.class.booking"].sudo().search([
                ("partner_id", "=", partner.id),
                ("session_id", "in", upcoming_sessions.ids),
                ("state", "in", ("booked", "waitlisted")),
            ])
            booked_session_map = {b.session_id.id: b for b in active_bookings}
            active_passes = request.env["yoga.member.pass"].sudo().search([
                ("partner_id", "=", partner.id),
                ("state", "=", "active"),
            ])
            member_credits = sum(active_passes.mapped("remaining_credits"))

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

        return {
            "upcoming_sessions": upcoming_sessions,
            "grouped_sessions": grouped_sessions,
            "rooms": rooms,
            "packages": packages,
            "dropin_packages": dropin_packages,
            "multi_packages": multi_packages,
            "multi_grid_class": multi_grid_class,
            "package_count": len(packages),
            "instructors": instructors,
            "class_types": class_types,
            "total_mat_capacity": sum(rooms.mapped("max_capacity")),
            "room_count": len(rooms),
            "class_type_count": len(class_types),
            "total_open_sessions": len(upcoming_sessions),
            "total_available_slots": sum(upcoming_sessions.mapped("available_slots")),
            "cancellation_window_hours": window_hours,
            "is_logged_in": is_logged_in,
            "booked_session_map": booked_session_map,
            "member_credits": member_credits,
            "selected_category": category_filter or "",
            "selected_room": room_filter or 0,
            "category_options": list(CLASS_CATEGORY_LABELS.items()),
            "format_dt": format_dt,
            "format_day": format_day,
            "format_time": format_time,
            "format_idr": format_idr,
            "format_per_session": format_per_session,
            "format_savings_pct": format_savings_pct,
            "room_type_label": lambda k: ROOM_TYPE_LABELS.get(k, "Studio"),
            "level_label": lambda k: CLASS_LEVEL_LABELS.get(k, "Semua Level"),
            "category_label": lambda k: CLASS_CATEGORY_LABELS.get(k, "Regular"),
            "instructor_level_label": lambda k: INSTRUCTOR_LEVEL_LABELS.get(k, "Instruktur"),
            "studio_name": studio_name,
        }

    @http.route("/", type="http", auth="public", website=True, sitemap=True)
    def index(self, **kw):
        if kw.get("enable_editor"):
            return super().index(**kw)
        values = self._get_yoga_public_context(session_limit=6)
        return request.render("yoga_studio_management.website_yoga_homepage", values)

    @http.route(["/classes"], type="http", auth="public", website=True, sitemap=True)
    def yoga_public_classes(self, **kw):
        cat = (kw.get("category") or "").strip()
        room_raw = kw.get("room")
        room_id = int(room_raw) if room_raw and str(room_raw).isdigit() else None
        values = self._get_yoga_public_context(
            session_limit=40,
            category_filter=cat or None,
            room_filter=room_id,
        )
        return request.render("yoga_studio_management.website_yoga_classes_page", values)

    @http.route(["/packages"], type="http", auth="public", website=True, sitemap=True)
    def yoga_public_packages(self, **kw):
        values = self._get_yoga_public_context(session_limit=6)
        return request.render("yoga_studio_management.website_yoga_packages_page", values)
