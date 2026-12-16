# Copyright 2026 ACSONE SA/NV (<http://acsone.eu>)
# License AGPL-3.0 or later (http://www.gnu.org/licenses/agpl.html).

from odoo import fields, models


class ResPartner(models.Model):
    _inherit = "res.partner"

    partner_delivery_zone_ids = fields.One2many(
        comodel_name="res.partner.delivery.zone",
        inverse_name="partner_id",
        string="Delivery Zones",
    )
