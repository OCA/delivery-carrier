# Copyright 2026 ACSONE SA/NV
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).

from odoo import api, models


class StockPicking(models.Model):
    _inherit = "stock.picking"

    @api.depends("sale_id.delivery_zone_id")
    def _compute_delivery_zone_id(self):
        result = super()._compute_delivery_zone_id()
        for picking in self.filtered("sale_id"):
            picking.delivery_zone_id = picking.sale_id.delivery_zone_id
        return result
