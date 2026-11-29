from datetime import timedelta
from odoo import fields, models, _
from odoo.exceptions import UserError


class YogaFreezePassWizard(models.TransientModel):
    _name = "yoga.freeze.pass.wizard"
    _description = "Wizard Pembekuan / Cuti Paket Yoga (Freeze Pass)"

    pass_id = fields.Many2one(
        comodel_name="yoga.member.pass",
        string="Paket Yoga",
        required=True,
        readonly=True,
    )
    freeze_days = fields.Integer(
        string="Durasi Cuti (Hari)",
        required=True,
        default=7,
        help="Berapa hari paket akan dibekukan.",
    )
    reason = fields.Char(
        string="Alasan Cuti / Freeze",
        required=True,
        placeholder="misal: Cuti medis / ke luar kota",
    )

    def action_confirm_freeze(self):
        self.ensure_one()
        y_pass = self.pass_id
        if y_pass.state != "active":
            raise UserError(_("Hanya paket dengan status Active yang dapat dibekukan/cuti."))

        product = y_pass.product_id
        max_days = product.max_freeze_days or 14
        max_count = product.max_freeze_count or 1

        if y_pass.freeze_count >= max_count:
            raise UserError(_("Batas frekuensi cuti untuk paket ini sudah tercapai (%s kali).") % max_count)

        if (y_pass.freeze_days_used + self.freeze_days) > max_days:
            raise UserError(
                _("Total hari cuti melebihi batas maksimal (%s hari). Sisa hari cuti: %s hari.")
                % (max_days, max_days - y_pass.freeze_days_used)
            )

        today = fields.Date.context_today(self)
        y_pass.write({
            "state": "frozen",
            "frozen_date": today,
            "freeze_count": y_pass.freeze_count + 1,
            # Perpanjang tanggal expiry otomatis sesuai durasi freeze
            "expiry_date": y_pass.expiry_date + timedelta(days=self.freeze_days) if y_pass.expiry_date else False,
            "freeze_days_used": y_pass.freeze_days_used + self.freeze_days,
        })
        y_pass.message_post(
            body=_(
                "Paket dibekukan (Freeze) selama %s hari. Alasan: %s. Tanggal kedaluwarsa diperpanjang menjadi %s."
            )
            % (self.freeze_days, self.reason, y_pass.expiry_date)
        )
