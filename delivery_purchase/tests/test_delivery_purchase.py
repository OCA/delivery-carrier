# License AGPL-3 - See http://www.gnu.org/licenses/agpl-3.0.html

from odoo import Command
from odoo.exceptions import ValidationError
from odoo.tests import Form
from odoo.tools import mute_logger

from odoo.addons.base.tests.common import BaseCommon


class TestDeliveryPurchaseBase(BaseCommon):
    _test_user_groups = (
        "stock.group_stock_manager",
        "base.group_system",
        "purchase.group_purchase_user",
    )

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.env = cls.env(context=dict(cls.env.context, test_delivery_purchase=True))
        cls.delivery_product = cls.env["product.product"].create(
            {"name": "Delivery test product"}
        )
        cls.carrier_fixed = cls.env["delivery.carrier"].create(
            {
                "product_id": cls.delivery_product.id,
                "delivery_type": "fixed",
                "fixed_price": 20,
                "name": "Carrier Test",
            }
        )
        cls.carrier_rules = cls.env["delivery.carrier"].create(
            {
                "name": "Carrier Rule",
                "product_id": cls.delivery_product.id,
                "delivery_type": "base_on_rule",
                "price_rule_ids": [
                    Command.create(
                        {
                            "variable": "weight",
                            "operator": ">",
                            "max_value": 5,
                            "list_base_price": "30",
                        },
                    ),
                    Command.create(
                        {
                            "variable": "weight",
                            "operator": "<=",
                            "max_value": 5,
                            "list_base_price": "10",
                        },
                    ),
                ],
            }
        )
        cls.partner = cls.env["res.partner"].create(
            {
                "name": "Test partner",
                "property_delivery_carrier_id": cls.carrier_fixed.id,
            }
        )
        cls.product = cls.env["product.product"].create({"name": "Test product"})
        purchase_form = Form(cls.env["purchase.order"])
        purchase_form.partner_id = cls.partner
        with purchase_form.order_line.new() as purchase_line_form:
            purchase_line_form.product_id = cls.product
            purchase_line_form.price_unit = 1
        cls.purchase = purchase_form.save()
        cls.purchase_line = cls.purchase.order_line

    def _action_picking_validate(self, picking):
        picking.button_validate()


class TestDeliveryPurchase(TestDeliveryPurchaseBase):
    def test_onchange_partner_id(self):
        self.assertEqual(self.purchase.carrier_id, self.carrier_fixed)

    def test_purchase_delivery_line_invoice_status(self):
        self.purchase.button_confirm()
        self.assertEqual(self.purchase.invoice_status, "no")
        self.purchase._create_delivery_line(
            self.purchase.carrier_id, self.purchase.delivery_price
        )
        delivery_line = self.purchase.order_line.filtered(lambda x: x.is_delivery)
        self.assertEqual(delivery_line.qty_to_invoice, 0)
        self.assertEqual(self.purchase.invoice_status, "no")
        picking = self.purchase.picking_ids
        picking.carrier_id = False
        self._action_picking_validate(picking)
        self.assertEqual(delivery_line.qty_to_invoice, 1)
        self.assertEqual(self.purchase.invoice_status, "to invoice")

    @mute_logger("odoo.models.unlink")
    def test_purchase_picking_price(self):
        carrier = self.env["delivery.carrier"].create(
            {
                "name": "Carrier Rule custom",
                "product_id": self.delivery_product.id,
                "delivery_type": "base_on_rule",
                "price_rule_ids": [
                    Command.create(
                        {
                            "variable": "quantity",
                            "operator": ">=",
                            "max_value": 1,
                            "list_base_price": 0,
                            "list_price": 1,
                            "variable_factor": "quantity",
                        },
                    )
                ],
            }
        )
        self.purchase.carrier_id = carrier
        self.assertEqual(self.purchase.delivery_price, 1)
        self.purchase.button_confirm()
        self.assertEqual(self.purchase.delivery_price, 1)
        picking = self.purchase.picking_ids
        self.assertEqual(picking.carrier_id, carrier)
        self.assertEqual(picking.carrier_price, 1)
        purchase_form = Form(self.purchase)
        with purchase_form.order_line.edit(0) as line_form:
            line_form.product_qty = 2
        purchase_form.save()
        self.assertEqual(self.purchase.delivery_price, 1)
        self.assertEqual(picking.carrier_price, 1)
        res = picking.button_validate()
        if isinstance(res, dict):
            wizard = (
                self.env[res["res_model"]].with_context(**res["context"]).create({})
            )
            wizard.process()
        self.assertEqual(picking.state, "done")
        self.assertEqual(picking.carrier_price, 2)

    def test_delivery_purchase(self):
        self.assertEqual(self.purchase.delivery_price, 20)
        self.purchase.carrier_id = self.carrier_rules.id
        self.assertEqual(self.purchase.delivery_price, 10)
        self.purchase_line.product_id.weight = 8
        # Change price unit to amount_total change call compute
        self.purchase_line.price_unit = 2
        self.assertEqual(self.purchase.delivery_price, 30)

    def test_picking_carrier_01(self):
        self.assertEqual(self.purchase.delivery_price, 20)
        self.purchase.button_confirm()
        picking = self.purchase.picking_ids
        self.assertEqual(picking.carrier_id, self.carrier_fixed)
        self.assertEqual(picking.carrier_price, 20)
        picking.carrier_id = self.carrier_rules.id
        self._action_picking_validate(picking)
        self.assertEqual(picking.carrier_price, 10)
        self.assertEqual(
            len(self.purchase.order_line.filtered(lambda x: x.is_delivery)), 1
        )
        self.assertEqual(self.purchase.delivery_price, 10)

    def test_picking_carrier_02(self):
        self.purchase.delivery_price = 0
        self.purchase.button_confirm()
        picking = self.purchase.picking_ids
        picking.carrier_id = self.carrier_fixed
        self._action_picking_validate(picking)
        self.assertEqual(picking.carrier_price, 20)
        delivery_line = self.purchase.order_line.filtered(lambda x: x.is_delivery)
        self.assertEqual(delivery_line.delivery_picking_orig_id, picking)
        self.assertEqual(self.purchase.delivery_price, 20)

    @mute_logger("odoo.models.unlink")
    def test_picking_carrier_multi(self):
        self.purchase.order_line.product_qty = 2
        self.purchase.button_confirm()
        picking = self.purchase.picking_ids
        picking.carrier_id = self.carrier_fixed
        for move in picking.move_ids:
            move.quantity = 1
        res = picking.button_validate()
        model = self.env[res["res_model"]].with_context(**res["context"])
        model.create({}).process_cancel_backorder()
        self.assertEqual(picking.carrier_price, 20)
        delivery_line = self.purchase.order_line.filtered(lambda x: x.is_delivery)
        self.assertEqual(delivery_line.delivery_picking_orig_id, picking)
        self.assertEqual(self.purchase.delivery_price, 20)
        new_picking = self.purchase.picking_ids - picking
        new_picking.carrier_id = self.carrier_rules
        self._action_picking_validate(new_picking)
        self.assertEqual(new_picking.carrier_price, 10)
        new_delivery_line = (
            self.purchase.order_line.filtered(lambda x: x.is_delivery) - delivery_line
        )
        self.assertEqual(new_delivery_line.delivery_picking_orig_id, new_picking)
        self.assertEqual(self.purchase.delivery_price, 30)

    def test_onchange_picking_carrier_invoice_policy_real(self):
        self.carrier_rules.invoice_policy = "real"
        self.purchase.carrier_id = False
        self.purchase.button_confirm()
        picking = self.purchase.picking_ids
        picking.carrier_id = self.carrier_rules.id
        self._action_picking_validate(picking)
        self.assertEqual(picking.carrier_id, self.carrier_rules)
        self.assertEqual(picking.carrier_price, 10)
        self.assertEqual(self.purchase.carrier_id, self.carrier_rules)
        delivery_line = self.purchase.order_line.filtered(lambda x: x.is_delivery)
        self.assertEqual(delivery_line.delivery_picking_orig_id, picking)
        self.assertEqual(self.purchase.delivery_price, 10)

    def test_picking_no_create_delivery_line_on_po(self):
        self.env["ir.config_parameter"].set_bool(
            "delivery_purchase.no_create_delivery_line_on_po", "True"
        )
        self.purchase.carrier_id = False
        self.purchase.button_confirm()
        picking = self.purchase.picking_ids
        picking.carrier_id = self.carrier_rules.id
        self._action_picking_validate(picking)
        self.assertEqual(picking.carrier_price, 10)
        self.assertFalse(self.purchase.order_line.filtered(lambda x: x.is_delivery))

    def test_picking_with_backorders(self):
        self.env["ir.config_parameter"].set_bool(
            "delivery_purchase.use_delivered_qty_to_set_cost", "True"
        )
        self.product.weight = 1
        purchase_form = Form(self.env["purchase.order"])
        purchase_form.partner_id = self.partner
        purchase_form.carrier_id = self.carrier_rules
        with purchase_form.order_line.new() as purchase_line_form:
            purchase_line_form.product_id = self.product
            purchase_line_form.product_qty = 10
            purchase_line_form.price_unit = 1
        purchase = purchase_form.save()
        self.assertEqual(purchase.delivery_price, 30)
        purchase.button_confirm()
        picking = purchase.picking_ids
        picking.move_ids.quantity = 4
        backorder_wizard_dict = picking.button_validate()
        backorder_wizard = Form(
            self.env[backorder_wizard_dict["res_model"]].with_context(
                **backorder_wizard_dict["context"]
            )
        ).save()
        backorder_wizard.process()
        self.assertEqual(picking.carrier_price, 10)
        other_picking = purchase.picking_ids - picking
        other_picking.move_ids.filtered(
            lambda ml: ml.product_id == self.product
        ).quantity = 6
        other_picking.button_validate()
        self.assertEqual(other_picking.carrier_price, 30)

    def test_picking_with_backorders_ordered_qty(self):
        self.product.weight = 1
        purchase_form = Form(self.env["purchase.order"])
        purchase_form.partner_id = self.partner
        purchase_form.carrier_id = self.carrier_rules
        with purchase_form.order_line.new() as purchase_line_form:
            purchase_line_form.product_id = self.product
            purchase_line_form.product_qty = 10
            purchase_line_form.price_unit = 1
        purchase = purchase_form.save()
        purchase.button_confirm()
        picking = purchase.picking_ids
        picking.move_ids.quantity = 4
        backorder_wizard_dict = picking.button_validate()
        backorder_wizard = Form(
            self.env[backorder_wizard_dict["res_model"]].with_context(
                **backorder_wizard_dict["context"]
            )
        ).save()
        backorder_wizard.process()
        self.assertEqual(picking.carrier_price, 30)

    def test_free_over_carrier(self):
        self.carrier_fixed.write({"free_over": True, "amount": 1})
        rate = self.carrier_fixed.purchase_rate_shipment(self.purchase)
        self.assertTrue(rate["success"])
        self.assertEqual(rate["price"], 0.0)
        self.assertIn("shipping is free", rate["warning_message"])
        line = self.purchase._create_delivery_line(self.carrier_fixed, 0.0)
        self.assertIn("Free Shipping", line.name)
        self.purchase.button_confirm()
        picking = self.purchase.picking_ids
        self._action_picking_validate(picking)
        self.assertEqual(picking.carrier_price, 0.0)

    def test_carrier_address_not_matching(self):
        self.assertEqual(
            self.carrier_fixed._get_delivery_partner_from_purchase(self.purchase),
            self.partner,
        )
        country_es = self.env.ref("base.es")
        country_us = self.env.ref("base.us")
        self.partner.country_id = country_us
        self.carrier_fixed.country_ids = [Command.set(country_es.ids)]
        self.carrier_rules.country_ids = [Command.set(country_es.ids)]
        res_fixed = self.carrier_fixed.purchase_rate_shipment(self.purchase)
        self.assertFalse(res_fixed["success"])
        res_rule = self.carrier_rules.purchase_rate_shipment(self.purchase)
        self.assertFalse(res_rule["success"])
        self.purchase.carrier_id = self.carrier_rules
        self.purchase.button_confirm()
        with self.assertRaisesRegex(ValidationError, "no matching delivery rule"):
            self._action_picking_validate(self.purchase.picking_ids)

    def test_carrier_different_currency(self):
        other_currency = self.env["res.currency"].search(
            [("id", "!=", self.env.company.currency_id.id)], limit=1
        )
        if not other_currency:
            self.skipTest("No second currency available")
        self.purchase.currency_id = other_currency
        res_fixed = self.carrier_fixed.purchase_rate_shipment(self.purchase)
        self.assertTrue(res_fixed["success"])
        res_rule = self.carrier_rules.purchase_rate_shipment(self.purchase)
        self.assertTrue(res_rule["success"])

    def test_carrier_rule_no_match_user_error(self):
        carrier_no_match = self.env["delivery.carrier"].create(
            {
                "name": "Carrier High Weight",
                "product_id": self.delivery_product.id,
                "delivery_type": "base_on_rule",
                "price_rule_ids": [
                    Command.create(
                        {
                            "variable": "weight",
                            "operator": ">",
                            "max_value": 100,
                            "list_base_price": "50",
                        }
                    )
                ],
            }
        )
        res = carrier_no_match.purchase_rate_shipment(self.purchase)
        self.assertFalse(res["success"])
        self.assertTrue(res["error_message"])
