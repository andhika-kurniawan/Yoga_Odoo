from odoo import fields, http
from odoo.http import request
from odoo.addons.website.controllers.main import Website


class YogaStudioWebsite(Website):

    def _get_yoga_public_context(self, session_limit=6):
        now = fields.Datetime.now()
        upcoming_sessions = request.env["yoga.class.session"].sudo().search(
            [
                ("state", "in", ("open", "full")),
                ("start_datetime", ">=", now),
            ],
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
            limit=6,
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
            return tz_dt.strftime("%d %b, %H:%M")

        def format_idr(amount):
            if currency and currency.name == "IDR":
                return f"Rp {int(round(amount)):,}".replace(",", ".")
            return f"{currency.symbol or ''} {amount:,.0f}"

        return {
            "upcoming_sessions": upcoming_sessions,
            "rooms": rooms,
            "packages": packages,
            "instructors": instructors,
            "class_types": class_types,
            "format_dt": format_dt,
            "format_idr": format_idr,
            "studio_name": "Surya Shala Jakarta",
        }

    @http.route("/", type="http", auth="public", website=True, sitemap=True)
    def index(self, **kw):
        # Jika user membuka mode editor Website Builder (?enable_editor=1), biarkan Odoo melayani editor standar
        if kw.get("enable_editor"):
            return super().index(**kw)
        values = self._get_yoga_public_context(session_limit=6)
        return request.render("yoga_studio_management.website_yoga_homepage", values)

    @http.route(["/classes"], type="http", auth="public", website=True, sitemap=True)
    def yoga_public_classes(self, **kw):
        values = self._get_yoga_public_context(session_limit=30)
        return request.render("yoga_studio_management.website_yoga_classes_page", values)

    @http.route(["/packages"], type="http", auth="public", website=True, sitemap=True)
    def yoga_public_packages(self, **kw):
        values = self._get_yoga_public_context(session_limit=6)
        return request.render("yoga_studio_management.website_yoga_packages_page", values)
