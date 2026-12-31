# Copyright 2020 Hunki Enterprises BV
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).
import base64
from unittest.mock import patch

from odoo.exceptions import UserError

from odoo.addons.delivery.tests.common import DeliveryCommon


class TestShippingLabel(DeliveryCommon):
    def test_attach_shipping_label(self):
        """Test if attaching labels works correctly"""
        wh = self.env["stock.warehouse"].search(
            [("company_id", "=", self.env.company.id)], limit=1
        )
        picking = self.env["stock.picking"].create(
            {
                "picking_type_id": wh.in_type_id.id,
                "location_id": self.ref("stock.stock_location_customers"),
                "location_dest_id": wh.lot_stock_id.id,
            }
        )
        label = picking.with_context(
            # test if the function protect against an unwanted key in the context
            default_type="binary",
        ).attach_shipping_label(
            dict(
                name="hello_world.pdf",
                file=base64.b64encode(bytes("hello world", "utf8")),
                file_type="pdf",
                package_id=self.env["stock.package"].create(dict(name="package")).id,
            )
        )
        self.assertEqual(label.name, "hello_world.pdf")
        with self.assertRaises(UserError):
            picking._check_existing_shipping_label()

    def test_attach_shipping_label_drops_default_type(self):
        wh = self.env["stock.warehouse"].search(
            [("company_id", "=", self.env.company.id)], limit=1
        )
        picking = self.env["stock.picking"].create(
            {
                "picking_type_id": wh.out_type_id.id,
                "location_id": wh.lot_stock_id.id,
                "location_dest_id": self.ref("stock.stock_location_customers"),
            }
        )
        # "out" is not a valid type of ir.attachment
        label = picking.with_context(default_type="out").attach_shipping_label(
            {
                "name": "label.pdf",
                "file": base64.b64encode(b"label"),
                "file_type": "pdf",
            }
        )
        self.assertEqual(label.type, "binary")
        self.assertEqual(label.res_model, "stock.picking")
        self.assertEqual(label.res_id, picking.id)

    def test_send_shipping_attaches_labels(self):
        wh = self.env["stock.warehouse"].search(
            [("company_id", "=", self.env.company.id)], limit=1
        )
        picking = self.env["stock.picking"].create(
            {
                "picking_type_id": wh.out_type_id.id,
                "location_id": wh.lot_stock_id.id,
                "location_dest_id": self.ref("stock.stock_location_customers"),
            }
        )
        package = self.env["stock.package"].create({"name": "package"})
        carrier_result = [
            {
                "exact_price": 5.0,
                "tracking_number": False,
                "labels": [
                    {
                        "name": "label.zpl",
                        "file": base64.b64encode(b"label"),
                        "file_type": "zpl",
                        "package_id": package.id,
                    }
                ],
            }
        ]
        with patch.object(
            type(self.carrier), "fixed_send_shipping", return_value=carrier_result
        ):
            self.carrier.send_shipping(picking)
        label = self.env["shipping.label"].search(
            [("res_model", "=", "stock.picking"), ("res_id", "=", picking.id)]
        )
        self.assertEqual(len(label), 1)
        self.assertEqual(label.name, "label.zpl")
        self.assertEqual(label.raw, b"label")
        self.assertEqual(label.file_type, "zpl")
        self.assertEqual(label.package_id, package)
