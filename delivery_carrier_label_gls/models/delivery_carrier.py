# Copyright 2021 ACSONE SA/NV
# License AGPL-3.0 or later (http://www.gnu.org/licenses/agpl).

import json
import logging

from odoo import api, fields, models
from odoo.exceptions import ValidationError

_logger = logging.getLogger(__name__)


class DeliveryCarrier(models.Model):
    _inherit = "delivery.carrier"

    delivery_type = fields.Selection(
        selection_add=[("gls", "GLS")],
        ondelete={
            "gls": lambda recs: recs.write({"delivery_type": "fixed", "fixed_price": 0})
        },
    )

    gls_contact_id = fields.Char(
        string="International",
        size=10,
        help="GLS Contact ID given with your GLS contract (10 characters, "
        "e.g. 056A165x14 for Belgium). It identifies your pickup address, "
        "not your portal login.",
    )
    gls_url = fields.Char(
        string="Service Url",
        help="Base URL of the GLS REST service. For a locally installed "
        "GLS ShipIT, point to its backend (e.g. "
        "https://host:8443/backend/rs/). For the developer portal "
        "(authentication mode 'Developer portal app'), use your country's "
        "API product on the GLS gateway, e.g. "
        "https://api.gls-group.net/glsbel-yourglsbe-api-v1 for Belgium.",
    )
    gls_url_test = fields.Char(
        string="Test Service Url",
        help="Base URL of the GLS REST service in test mode, e.g. "
        "https://api-sandbox.gls-group.net/glsbel-yourglsbe-api-v1 for "
        "the Belgium API product in the GLS sandbox.",
    )
    gls_auth_mode = fields.Selection(
        string="Authentication mode",
        selection=[
            ("basic", "User / password"),
            ("oauth2", "Developer portal app (Authentication API v2)"),
        ],
        default="basic",
        help=(
            "Basic authentication is used for a locally hosted GLS ShipIT "
            "backend. The centrally hosted GLS ShipIT Farm requires an OAuth "
            "token from the GLS Authentication API v2, sent as a Bearer token "
            "on every request. In that mode the carrier account's credentials "
            "are the developer portal app client id and secret."
        ),
    )
    gls_auth_url = fields.Char(
        string="Authentication Service Url",
        help="Base URL of the GLS Authentication API v2 (production), e.g. "
        "https://api.gls-group.net/oauth2/v2",
    )
    gls_auth_url_test = fields.Char(
        string="Test Authentication Service Url",
        help="Base URL of the GLS Authentication API v2 (sandbox), e.g. "
        "https://api-sandbox.gls-group.net/oauth2/v2",
    )
    gls_access_token = fields.Char(copy=False, groups="base.group_system")
    gls_token_expiration = fields.Datetime(copy=False, groups="base.group_system")
    gls_url_tracking = fields.Char(
        string="URL Tracking",
        default="https://gls-group.eu/EU/en/parcel-tracking?match=%s",
        help="Root URL for parcel tracking. Needs a %s for the tracking reference.",
    )
    gls_label_format = fields.Selection(
        string="Label format",
        selection=[
            ("pdf", "PDF"),
            ("zebra", "Zebra"),
            ("intermec", "Intermec"),
            ("datamax", "Datamax"),
            ("toshiba", "Toshiba"),
        ],
        default="pdf",
    )
    gls_label_template = fields.Selection(
        string="Label Template",
        selection=[
            ("D_200", "D200"),
            ("PF_4_I", "PF4I"),
            ("PF_4_I_200", "PF4I200"),
            ("PF_4_I_300", "PF4I300"),
            ("PF_8_D_200", "PF8D200"),
            ("T_200_BF", "T200BF"),
            ("T_300_BF", "T300BF"),
            ("ZPL_200", "ZPL200"),
            ("ZPL_300", "ZPL300"),
        ],
        default=False,
    )
    gls_return_partner_id = fields.Many2one(
        "res.partner",
        string="Return Address",
        help="If set, this partner's address will be used on the return label.",
    )

    @api.constrains("gls_return_partner_id")
    def _check_gls_return_partner_id(self):
        records_to_check = self.filtered(
            lambda c: c.delivery_type == "gls" and c.gls_return_partner_id
        )
        for carrier in records_to_check:
            carrier.gls_return_partner_id._gls_prepare_address()

    @api.constrains(
        "delivery_type",
        "gls_contact_id",
        "gls_url_tracking",
        "gls_label_format",
        "carrier_account_id",
    )
    def _check_gls_fields(self):
        gls_field_names = [
            "gls_contact_id",
            "gls_url_tracking",
            "gls_label_format",
            "carrier_account_id",
        ]
        gls_records = self.filtered(lambda c: c.delivery_type == "gls")
        for rec in gls_records:
            for field_name in gls_field_names:
                value = rec[field_name]
                if not value:
                    field = rec._fields[field_name]
                    description_string = field._description_string(self.env)
                    raise ValidationError(
                        self.env._(
                            "The GLS field '%(field)s' is required for carrier "
                            "%(carrier)s",
                            field=description_string,
                            carrier=rec.name,
                        )
                    )

        for rec in self - gls_records:
            if any(
                rec[f]
                for f in gls_field_names
                if f
                not in ("carrier_account_id", "gls_label_format", "gls_url_tracking")
            ):
                raise ValidationError(
                    self.env._(
                        "Incorrect GLS parameters set on carrier %(carrier)s.",
                        carrier=rec.name,
                    )
                )

    @api.constrains(
        "delivery_type",
        "prod_environment",
        "gls_url",
        "gls_url_test",
        "gls_auth_mode",
        "gls_auth_url",
        "gls_auth_url_test",
    )
    def _check_gls_url(self):
        for rec in self.filtered(lambda c: c.delivery_type == "gls"):
            if not rec.prod_environment and not rec.gls_url_test:
                raise ValidationError(
                    self.env._(
                        "The GLS field 'Test Service Url' is required in test mode"
                    )
                )
            if rec.prod_environment and not rec.gls_url:
                raise ValidationError(
                    self.env._(
                        "The GLS field 'Service Url' is required in non test mode"
                    )
                )
            if rec.gls_auth_mode == "oauth2":
                auth_url_key = (
                    "gls_auth_url" if rec.prod_environment else "gls_auth_url_test"
                )
                if not rec[auth_url_key]:
                    field = rec._fields[auth_url_key]
                    raise ValidationError(
                        self.env._(
                            "The GLS field '%(field)s' is required in "
                            "'%(mode)s' authentication mode",
                            field=field._description_string(self.env),
                            mode=rec.gls_auth_mode,
                        )
                    )

    def gls_send_shipping(self, pickings):
        return [
            {"exact_price": 0.0, "tracking_number": picking.gls_send_shipping()}
            for picking in pickings
        ]

    @api.model
    def gls_tracking_url(self, tracking_number):
        return self.gls_url_tracking % tracking_number

    def gls_get_tracking_link(self, pickings):
        self.ensure_one()
        links = []
        for package in pickings.move_line_ids.result_package_id:
            if package.parcel_tracking:
                links.append(
                    [
                        package.parcel_tracking,
                        self.gls_tracking_url(package.parcel_tracking),
                    ]
                )
        if not links:
            return False
        if len(links) == 1:
            return links[0][1]
        # the picking tracking URL supports a JSON list of [name, url] pairs
        # for several packages (see stock.picking.open_website_url)
        return json.dumps(links)

    def gls_cancel_shipment(self, pickings):
        if pickings.move_line_ids.result_package_id.filtered("report_id"):
            msg = self.env._("Packages cannot be canceled after the End of Day report.")
            raise ValidationError(msg)
        for picking in pickings:
            picking.gls_cancel_shipment()

    def _get_gls_client(self):
        """Return a GLS connection client using this carrier configuration."""
        # the client checks all parameters, so nothing needed here.
        self.ensure_one()
        return self.env["delivery.client.gls"].create({"carrier_id": self.id})

    def action_gls_test_connection(self):
        self.ensure_one()
        self._get_gls_client().test_connection()
        return {
            "type": "ir.actions.client",
            "tag": "display_notification",
            "params": {
                "type": "success",
                "title": self.env._("GLS connection test"),
                "message": self.env._(
                    "Connection to the GLS %(env)s environment successful.",
                    env="sandbox" if not self.prod_environment else "production",
                ),
                "sticky": False,
            },
        }

    def write(self, vals):
        if "prod_environment" in vals:
            # the cached token belongs to the previous environment
            vals.setdefault("gls_access_token", False)
            vals.setdefault("gls_token_expiration", False)
        return super().write(vals)
