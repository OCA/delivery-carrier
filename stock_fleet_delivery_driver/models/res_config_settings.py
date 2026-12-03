# Copyright 2026 Sobware
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).

from odoo import fields, models


class ResConfigSettings(models.TransientModel):
    _inherit = "res.config.settings"

    print_delivery_fleet_details = fields.Boolean(
        related="company_id.print_delivery_fleet_details",
        readonly=False,
    )
