# Copyright 2021 ACSONE SA/NV
# Copyright 2015 David BEAL @ Akretion
# License AGPL-3.0 or later (http://www.gnu.org/licenses/agpl.html).

import base64

from odoo import api, fields, models
from odoo.exceptions import UserError, ValidationError


class StockPackage(models.Model):
    _inherit = "stock.package"

    carrier_id = fields.Many2one(
        comodel_name="delivery.carrier",
        string="Delivery Carrier",
        readonly=True,
        copy=False,
    )
    report_id = fields.Many2one(
        comodel_name="delivery.report.gls",
        string="GLS Delivery Report",
        readonly=True,
        copy=False,
    )
    gls_package_ref = fields.Char("GLS Identifier", readonly=True, copy=False)
    gls_picking_id = fields.Many2one(
        comodel_name="stock.picking",
        string="Picking used in GLS",
        readonly=True,
        copy=False,
    )
    # formerly provided by base_delivery_carrier_label on stock.quant.package
    parcel_tracking = fields.Char(copy=False)
    gls_label_attachment_id = fields.Many2one(
        comodel_name="ir.attachment",
        string="GLS Shipping Label",
        readonly=True,
        copy=False,
    )

    def gls_cancel_shipment(self):
        self.ensure_one()
        if not self.parcel_tracking:
            raise ValidationError(
                self.env._("You cannot cancel a pack that wasn't sent to GLS.")
            )
        client = self.carrier_id._get_gls_client()
        client.cancel_parcel(self.parcel_tracking)
        self.parcel_tracking = False
        self.gls_package_ref = False
        self.gls_label_attachment_id.unlink()
        self.gls_label_attachment_id = False

    def _get_carrier_tracking_url(self):
        url = None
        if self.carrier_id.delivery_type == "gls" and self.parcel_tracking:
            url = self.carrier_id.gls_tracking_url(self.parcel_tracking)
        return url

    def open_tracking_url(self):
        self.ensure_one()
        url = self._get_carrier_tracking_url()
        if not url:
            raise UserError(self.env._("Cannot open tracking URL for this carrier."))
        return {"type": "ir.actions.act_url", "url": url, "target": "new"}

    def gls_validate_package(self):
        self.ensure_one()
        package_name = self.name or self.id
        allowed_product_types = ["PARCEL", "EXPRESS", "FREIGHT"]
        if self.package_type_id.shipper_package_code not in allowed_product_types:
            msg = self.env._(
                "The GLS package code for package %(package)s should be in %(types)s.",
                package=package_name,
                types=", ".join(allowed_product_types),
            )
            raise ValidationError(msg)
        if not self.gls_picking_id:
            msg = self.env._(
                "The GLS picking is missing on package %(package)s.",
                package=package_name,
            )
            raise ValidationError(msg)
        if not self.shipping_weight:
            msg = self.env._(
                "The shipping weight is missing on package %(package)s.",
                package=package_name,
            )
            raise ValidationError(msg)

    def _gls_prepare_shipment(self):
        weight = max(self.shipping_weight, 0.1)  # GLS API requirement
        reference = (self.gls_picking_id.name or f"PICKING{self.id}")[:40]
        partner = self.gls_picking_id.partner_id
        return {
            "Product": self.package_type_id.shipper_package_code,
            "Consignee": {"Address": partner._gls_prepare_address()},
            "ShipmentUnit": [{"Weight": f"{weight:05.2f}"}],
            "ShipmentReference": [reference],
            "Service": self._gls_prepare_package_service(),
        }

    def gls_send_shipping_package(self):
        self.ensure_one()
        self.gls_validate_package()
        client = self.carrier_id._get_gls_client()
        response = client.create_parcel({"Shipment": self._gls_prepare_shipment()})

        assert len(response["CreatedShipment"]["ParcelData"]) == 1  # :-/
        parcel_data = response["CreatedShipment"]["ParcelData"][0]
        tracking = parcel_data["TrackID"]
        # avoid paying for lost API calls
        self.env.cr.postrollback.add(lambda: client.cancel_parcel(tracking))
        self.parcel_tracking = tracking
        self.gls_package_ref = parcel_data["ParcelNumber"]
        label_content = response["CreatedShipment"]["PrintData"]
        self._gls_label_package(label_content)

    @api.model
    def _gls_prepare_package_service(self):
        if not self.gls_picking_id.gls_parcel_shop:
            service = [{"Service": {"ServiceName": "service_flexdelivery"}}]
        else:
            details = {
                "ServiceName": "service_shopdelivery",
                "ParcelShopID": self.gls_picking_id.gls_parcel_shop,
            }
            service = [{"ShopDelivery": details}]
        return service

    def _gls_label_package(self, label_data):
        """Attach the GLS label to the picking as a plain ir.attachment.

        The name starts with the core delivery label prefix
        (delivery.carrier._get_delivery_label_prefix()), so the labels
        show up in the picking chatter and are printed by the core
        'Shipping Labels' report (stock_delivery).
        """
        self.ensure_one()
        extension = "pdf" if self.carrier_id.gls_label_format == "pdf" else "txt"
        label_prefix = self.carrier_id._get_delivery_label_prefix()
        name = f"{label_prefix}-{self.name or self.id}.{extension}"
        attachment = self.env["ir.attachment"].create(
            {
                "name": name,
                "raw": base64.b64decode(label_data[0]["Data"]),
                "res_id": self.gls_picking_id.id,
                "res_model": self.gls_picking_id._name,
            }
        )
        self.gls_label_attachment_id = attachment
        return attachment
