# Copyright 2026 Sobware
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).

from odoo import fields, models


class ResCompany(models.Model):
    _inherit = "res.company"

    print_delivery_fleet_details = fields.Boolean(
        default=False,
    )
