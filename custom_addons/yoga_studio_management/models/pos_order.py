from datetime import timedelta
from odoo import fields, models, _


class PosOrder(models.Model):
    _inherit = "pos.order"

    def action_pos_order_paid(self):
        res = super().action_pos_order_paid()
        self._generate_yoga_passes_from_pos()
        return res

    def _generate_yoga_passes_from_pos(self):
        YogaPass = self.env["yoga.member.pass"].sudo()
        today = fields.Date.context_today(self)

        for order in self:
            if not order.partner_id or order.state not in ("paid", "done", "invoiced"):
                continue

            for line in order.lines:
                product = line.product_id
                if not product or not product.is_yoga_pass or line.qty <= 0:
                    continue

                existing = YogaPass.search([("pos_order_line_id", "=", line.id)], limit=1)
                if existing:
                    continue

                if not order.partner_id.is_yoga_member:
                    order.partner_id.sudo().write({"is_yoga_member": True})

                qty = max(1, int(line.qty))
                unit_price = (line.price_subtotal_incl / float(qty)) if qty else line.price_subtotal_incl
                validity = product.validity_days or 60

                for _idx in range(qty):
                    new_pass = YogaPass.create({
                        "partner_id": order.partner_id.id,
                        "product_id": product.id,
                        "total_credits": product.session_credits or 1,
                        "validity_days": validity,
                        "start_date": today,
                        "expiry_date": today + timedelta(days=validity),
                        "purchase_price": unit_price,
                        "pos_order_line_id": line.id,
                        "allowed_class_type_ids": [(6, 0, product.allowed_class_type_ids.ids)],
                    })
                    new_pass.message_post(body=_("Diterbitkan otomatis dari Kasir POS %s.") % order.name)
                    if product.activation_rule == "immediate":
                        new_pass.action_activate()
