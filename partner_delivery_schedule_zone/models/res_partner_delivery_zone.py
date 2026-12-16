# Copyright 2026 ACSONE SA/NV (<http://acsone.eu>)
# License AGPL-3.0 or later (http://www.gnu.org/licenses/agpl.html).

from odoo import api, fields, models


class ResPartnerDeliveryZone(models.Model):
    _name = "res.partner.delivery.zone"
    _description = "Customer Delivery Zone"
    _order = "sequence, id"

    partner_id = fields.Many2one(
        comodel_name="res.partner",
        required=True,
        ondelete="cascade",
        index=True,
    )
    sequence = fields.Integer(default=10)
    delivery_zone_id = fields.Many2one(
        comodel_name="partner.delivery.zone",
        required=True,
        ondelete="restrict",
    )
    delivery_schedule_ids = fields.Many2many(
        comodel_name="delivery.schedule",
        compute="_compute_delivery_schedule_ids",
        store=True,
        readonly=False,
        domain="[('delivery_zone_ids', 'in', "
        "delivery_zone_id and [delivery_zone_id] or [])]",
    )

    @api.depends("delivery_zone_id")
    def _compute_delivery_schedule_ids(self):
        for partner_zone in self:
            partner_zone.delivery_schedule_ids = (
                partner_zone.delivery_zone_id.delivery_schedule_ids
            )
