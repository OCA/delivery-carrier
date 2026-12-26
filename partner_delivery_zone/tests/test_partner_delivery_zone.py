# Copyright 2018 Tecnativa - Sergio Teruel
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).
from lxml import etree

from odoo import Command
from odoo.tests import tagged

from odoo.addons.base.tests.common import BaseCommon


@tagged("post_install", "-at_install")
class TestPartnerDeliveryZone(BaseCommon):
    _test_user_groups = None
    at_install = False
    post_install = True

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.warehouse = cls.env.ref("stock.warehouse0")
        cls.delivery_zone_a = cls.env["partner.delivery.zone"].create(
            {"name": "Delivery Zone A", "code": "10"}
        )
        cls.delivery_zone_b = cls.env["partner.delivery.zone"].create(
            {"name": "Delivery Zone A", "code": "10"}
        )
        cls.partner = cls.env["res.partner"].create(
            {"name": "test", "delivery_zone_id": cls.delivery_zone_a.id}
        )
        cls.product = cls.env["product.product"].create({"name": "test"})
        so = cls.env["sale.order"].new(
            {
                "partner_id": cls.partner.id,
                "order_line": [
                    Command.create(
                        {
                            "name": cls.product.name,
                            "product_id": cls.product.id,
                            "product_uom_qty": 10.0,
                            "product_uom_id": cls.product.uom_id.id,
                            "price_unit": 1000.00,
                        }
                    )
                ],
            }
        )
        cls.order = cls.env["sale.order"].create(so._convert_to_write(so._cache))
        cls.View = cls.env["ir.ui.view"]

    def test_partner_child_propagate(self):
        other_partner = self.env["res.partner"].create(
            {"name": "other partner", "delivery_zone_id": self.delivery_zone_b.id}
        )
        self.order.partner_shipping_id = other_partner
        self.assertEqual(self.order.delivery_zone_id, other_partner.delivery_zone_id)

    def test_sale_order_confirm(self):
        self.order.action_confirm()
        self.assertEqual(
            self.order.picking_ids.delivery_zone_id, self.partner.delivery_zone_id
        )

    def test_stock_picking(self):
        partner2 = self.env["res.partner"].create(
            {"name": "partner 2", "delivery_zone_id": self.delivery_zone_b.id}
        )
        self.order.action_confirm()
        self.order.picking_ids.partner_id = partner2
        self.assertEqual(self.order.picking_ids.delivery_zone_id, self.delivery_zone_b)

    def _get_ctx_from_view(self, res):
        partner_xml = etree.XML(res["arch"])
        partner_path = "//field[@name='child_ids']"
        partner_field = partner_xml.xpath(partner_path)[0]
        return partner_field.attrib.get("context", "{}")

    def test_default_line_discount_value(self):
        res = self.partner.get_view(
            view_id=self.env.ref("partner_delivery_zone.view_partner_form").id,
            view_type="form",
        )
        ctx = self._get_ctx_from_view(res)
        self.assertTrue("default_delivery_zone_id" in ctx)
        view = self.View.create(
            {
                "name": "test",
                "type": "form",
                "model": "res.partner",
                "arch": """
                <form>
                    <field name='child_ids'
                        context="{'default_name': 'test'}">
                    </field>
                </form>
            """,
            }
        )
        res = self.partner.get_view(view_id=view.id, view_type="form")
        ctx = self._get_ctx_from_view(res)
        self.assertTrue("default_delivery_zone_id" in ctx)

    def test_get_view_without_contacts(self):
        """Views without the contacts field are returned unchanged."""
        res = self.partner.get_view(view_type="list")
        self.assertNotIn("default_delivery_zone_id", res["arch"])
        view = self.View.create(
            {
                "name": "test",
                "type": "form",
                "model": "res.partner",
                "arch": "<form><field name='name'/></form>",
            }
        )
        res = self.partner.get_view(view_id=view.id, view_type="form")
        self.assertNotIn("default_delivery_zone_id", res["arch"])

    def test_order_assign_commercial_partner_delivery_zone(self):
        # For contact type partners the delivery zone get from commercial
        # partner
        self.child_partner_contact = self.env["res.partner"].create(
            {"name": "Partner contact", "type": "contact", "parent_id": self.partner.id}
        )
        self.child_partner_delivery = self.env["res.partner"].create(
            {
                "name": "Partner delivery",
                "type": "delivery",
                "parent_id": self.partner.id,
            }
        )

        self.order.partner_shipping_id = self.child_partner_contact
        self.assertEqual(self.order.delivery_zone_id, self.partner.delivery_zone_id)

        self.order.partner_shipping_id = self.child_partner_delivery
        self.assertFalse(self.order.delivery_zone_id)

    def test_picking_assign_commercial_partner_contact_zone(self):
        # For contact type partners the delivery zone get from commercial
        # partner
        self.child_partner_contact = self.env["res.partner"].create(
            {"name": "Partner contact", "type": "contact", "parent_id": self.partner.id}
        )
        self.order.action_confirm()
        picking = self.order.picking_ids[0]
        picking.partner_id = self.child_partner_contact
        self.assertEqual(picking.delivery_zone_id, self.partner.delivery_zone_id)

    def test_picking_assign_commercial_partner_delivery_zone(self):
        # For contact type partners the delivery zone get from commercial
        # partner
        self.child_partner_delivery = self.env["res.partner"].create(
            {
                "name": "Partner delivery",
                "type": "delivery",
                "parent_id": self.partner.id,
            }
        )
        self.order.action_confirm()
        picking = self.order.picking_ids[0]
        picking.partner_id = self.child_partner_delivery
        self.assertFalse(picking.delivery_zone_id)

    def test_change_delivery_zone(self):
        self.order.action_confirm()
        self.assertEqual(self.order.picking_ids.delivery_zone_id, self.delivery_zone_a)
        self.order.picking_ids.delivery_zone_id = self.delivery_zone_b
        self.assertEqual(self.order.delivery_zone_id, self.delivery_zone_b)
        self.order.delivery_zone_id = self.delivery_zone_a
        self.assertEqual(self.order.picking_ids.delivery_zone_id, self.delivery_zone_a)

    def test_chained_move_delivery_zone(self):
        """The zone of a preceding move comes from the order of the last one."""
        self.order.action_confirm()
        self.order.delivery_zone_id = self.delivery_zone_b
        delivery_move = self.order.picking_ids.move_ids
        previous_move = self.env["stock.move"].create(
            {
                "product_id": self.product.id,
                "product_uom_qty": 10.0,
                "uom_id": self.product.uom_id.id,
                "location_id": self.warehouse.lot_stock_id.id,
                "location_dest_id": delivery_move.location_id.id,
                "picking_type_id": self.warehouse.int_type_id.id,
                "move_dest_ids": [Command.link(delivery_move.id)],
            }
        )
        self.assertEqual(previous_move.get_original_move(), delivery_move)
        self.assertEqual(
            previous_move._get_new_picking_values()["delivery_zone_id"],
            self.delivery_zone_b.id,
        )

    def test_wharehouse_three_steps(self):
        self.warehouse.delivery_steps = "pick_pack_ship"
        self.order.action_confirm()
        for picking in self.order.picking_ids:
            self.assertEqual(picking.delivery_zone_id, self.order.delivery_zone_id)

    def test_wharehouse_three_steps_so_wo_delivery_zone(self):
        # If SO has not delivery zone, all pickings obtains the delivery zone
        # from shipping partner
        self.warehouse.delivery_steps = "pick_pack_ship"
        self.order.delivery_zone_id = False
        self.order.action_confirm()
        for picking in self.order.picking_ids:
            self.assertEqual(
                picking.delivery_zone_id,
                self.order.partner_shipping_id.delivery_zone_id,
            )
