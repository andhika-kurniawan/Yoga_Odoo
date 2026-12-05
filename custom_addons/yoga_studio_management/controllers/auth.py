import re
from urllib.parse import quote
from odoo import fields, http, _
from odoo.exceptions import AccessDenied, UserError, ValidationError
from odoo.http import request


class YogaStudioAuthController(http.Controller):

    def _safe_redirect(self, url, fallback="/my/yoga"):
        if url and isinstance(url, str) and url.startswith("/") and not url.startswith("//"):
            return url
        return fallback

    @http.route(["/yoga/login"], type="http", auth="public", methods=["GET", "POST"], website=True, sitemap=False)
    def yoga_member_login(self, **post):
        redirect_url = self._safe_redirect(post.get("redirect"), fallback="/my/yoga")
        if not request.env.user._is_public():
            return request.redirect(redirect_url)

        error = None
        login_val = (post.get("login") or "").strip()

        if request.httprequest.method == "POST":
            password = post.get("password") or ""
            if not login_val or not password:
                error = _("Masukkan alamat email dan kata sandi Anda.")
            else:
                try:
                    credential = {"login": login_val, "password": password, "type": "password"}
                    request.session.authenticate(request.db, credential)
                    return request.redirect(redirect_url)
                except AccessDenied:
                    error = _("Email atau kata sandi tidak sesuai. Silakan periksa kembali.")
                except Exception:
                    error = _("Gagal memproses login. Silakan coba beberapa saat lagi.")

        values = {
            "login": login_val,
            "redirect": redirect_url,
            "error": error,
            "info_msg": post.get("info_msg"),
        }
        return request.render("yoga_studio_management.yoga_login_page", values)

    @http.route(["/yoga/register"], type="http", auth="public", methods=["GET", "POST"], website=True, sitemap=True)
    def yoga_member_register(self, **post):
        redirect_url = self._safe_redirect(post.get("redirect"), fallback="/my/yoga")
        if not request.env.user._is_public():
            return request.redirect(redirect_url)

        error = None
        form_data = {
            "name": (post.get("name") or "").strip(),
            "login": (post.get("login") or "").strip().lower(),
            "mobile": (post.get("mobile") or "").strip(),
            "experience_level": post.get("experience_level") or "beginner",
            "injury_low_back": bool(post.get("injury_low_back")),
            "injury_knee": bool(post.get("injury_knee")),
            "injury_wrist": bool(post.get("injury_wrist")),
            "pregnancy": bool(post.get("pregnancy")),
            "medical_notes": (post.get("medical_notes") or "").strip(),
            "waiver_accepted": bool(post.get("waiver_accepted")),
            "redirect": redirect_url,
        }

        if request.httprequest.method == "POST":
            password = post.get("password") or ""
            confirm_password = post.get("confirm_password") or ""
            error = self._validate_registration(form_data, password, confirm_password)

            if not error:
                try:
                    Users = request.env["res.users"].sudo()
                    Partners = request.env["res.partner"].sudo()

                    # Jika member pernah didaftarkan di Front Desk / POS dengan email yang sama
                    # namun belum punya akun user, hubungkan langsung agar paket Pass lamanya terbawa!
                    existing_partner = Partners.search(
                        [("email", "=ilike", form_data["login"]), ("user_ids", "=", False)],
                        limit=1,
                    )

                    user_vals = {
                        "name": form_data["name"],
                        "login": form_data["login"],
                        "email": form_data["login"],
                        "password": password,
                        "active": True,
                    }
                    if existing_partner:
                        user_vals["partner_id"] = existing_partner.id

                    new_user = Users._create_user_from_template(user_vals)
                    today = fields.Date.context_today(new_user)

                    partner_vals = {
                        "name": form_data["name"],
                        "email": form_data["login"],
                        "mobile": form_data["mobile"],
                        "is_yoga_member": True,
                        "yoga_experience_level": form_data["experience_level"],
                        "yoga_injury_low_back": form_data["injury_low_back"],
                        "yoga_injury_knee": form_data["injury_knee"],
                        "yoga_injury_wrist": form_data["injury_wrist"],
                        "yoga_pregnancy": form_data["pregnancy"],
                        "yoga_medical_notes": form_data["medical_notes"] or False,
                        "yoga_waiver_signed": True,
                        "yoga_waiver_signed_date": today,
                    }
                    if not new_user.partner_id.phone:
                        partner_vals["phone"] = form_data["mobile"]
                    new_user.partner_id.sudo().write(partner_vals)

                    # Commit sebelum authenticate karena Odoo memakai cursor terpisah saat autentikasi sesi
                    request.env.cr.commit()
                    credential = {"login": form_data["login"], "password": password, "type": "password"}
                    request.session.authenticate(request.db, credential)

                    welcome = _("Selamat datang di Surya Shala, %s. Akun member Anda telah aktif.") % form_data["name"]
                    target = redirect_url
                    sep = "&" if "?" in target else "?"
                    return request.redirect(f"{target}{sep}yoga_msg={quote(str(welcome))}")
                except (UserError, ValidationError, ValueError) as exc:
                    request.env.cr.rollback()
                    error = str(exc)
                except Exception:
                    request.env.cr.rollback()
                    error = _("Pendaftaran belum berhasil diproses. Pastikan email belum terdaftar dan coba kembali.")

        values = dict(form_data, error=error)
        return request.render("yoga_studio_management.yoga_register_page", values)

    def _validate_registration(self, data, password, confirm_password):
        if not data["name"]:
            return _("Nama lengkap wajib diisi.")
        if not data["login"] or not re.match(r"^[^@\s]+@[^@\s]+\.[^@\s]+$", data["login"]):
            return _("Masukkan alamat email yang valid.")
        if not data["mobile"] or len(re.sub(r"\D", "", data["mobile"])) < 9:
            return _("Masukkan nomor WhatsApp aktif yang valid (minimal 9 digit).")
        if len(password) < 8:
            return _("Kata sandi minimal terdiri dari 8 karakter.")
        if password != confirm_password:
            return _("Konfirmasi kata sandi tidak cocok.")
        if not data["waiver_accepted"]:
            return _("Anda perlu menyetujui pernyataan kesehatan & Digital Waiver sebelum mendaftar.")
        if data["experience_level"] not in ("beginner", "intermediate", "advanced"):
            data["experience_level"] = "beginner"

        existing_user = request.env["res.users"].sudo().search(
            [("login", "=ilike", data["login"])], limit=1
        )
        if existing_user:
            return _("Email ini sudah terdaftar. Silakan masuk menggunakan akun Anda.")
        return None
