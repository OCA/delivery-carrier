# Copyright 2023 Tecnativa - Carlos Roca
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).
from odoo import fields, models


class StockPickingType(models.Model):
    _inherit = "stock.picking.type"

    avoid_set_number_of_packages = fields.Boolean()
    force_set_number_of_packages = fields.Selection(
        [
            ("always", "Always"),
            ("partner", "Partner condition"),
        ]
    )
    report_number_of_packages = fields.Many2one(
        "ir.actions.report",
        domain=[("model", "=", "stock.picking")],
        default=lambda self: self.env.ref(
            "delivery_package_number.action_delivery_package_number_report",
            raise_if_not_found=False,
        ),
    )
