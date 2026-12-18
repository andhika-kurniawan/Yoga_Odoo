from datetime import timedelta
from odoo import fields, models, _


class AccountMove(models.Model):
    _inherit = "account.move"

    yoga_pass_id = fields.Many2one(
        comodel_name="yoga.member.pass",
        string="Yoga Pass Terkait",
        readonly=True,
        copy=False,
        ondelete="set null",
        index=True,
    )

    def _compute_payment_state(self):
        res = super()._compute_payment_state()
        self._generate_yoga_passes_from_invoices()
        return res

    def _generate_yoga_passes_from_invoices(self):
        if self.env.context.get("skip_yoga_pass_generation"):
            return
        YogaPass = self.env["yoga.member.pass"].sudo()
        today = fields.Date.context_today(self)

        for move in self:
            if (
                move.move_type != "out_invoice"
                or move.state != "posted"
                or move.payment_state not in ("paid", "in_payment")
                or not move.partner_id
                or move.yoga_pass_id
            ):
                continue
            # Hindari duplikasi jika invoice dibuat otomatis dari POS Order
            if getattr(move, "pos_order_ids", False):
                continue

            for line in move.invoice_line_ids:
                product = line.product_id
                if not product or not product.is_yoga_pass or line.quantity <= 0:
                    continue

                existing = YogaPass.search([("invoice_line_id", "=", line.id)], limit=1)
                if existing:
                    continue

                if not move.partner_id.is_yoga_member:
                    move.partner_id.sudo().write({"is_yoga_member": True})

                qty = max(1, int(line.quantity))
                unit_price = (line.price_total / float(qty)) if qty else line.price_total
                validity = product.validity_days or 60

                for _idx in range(qty):
                    new_pass = YogaPass.create({
                        "partner_id": move.partner_id.id,
                        "product_id": product.id,
                        "total_credits": product.session_credits or 1,
                        "validity_days": validity,
                        "start_date": today,
                        "expiry_date": today + timedelta(days=validity),
                        "purchase_price": unit_price,
                        "invoice_line_id": line.id,
                        "allowed_class_type_ids": [(6, 0, product.allowed_class_type_ids.ids)],
                    })
                    new_pass.message_post(body=_("Diterbitkan otomatis dari Invoice %s.") % move.name)
                    if product.activation_rule == "immediate":
                        new_pass.action_activate()
