# Copyright 2026 ACSONE SA/NV
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).

from datetime import datetime

from freezegun import freeze_time

from odoo import Command
from odoo.tests import TransactionCase, tagged


@tagged("post_install", "-at_install")
class TestSaleDeliverySchedule(TransactionCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.env.user.tz = "UTC"
        cls.env.company.delivery_cutoff_minutes = 5
        cls.warehouse = cls.env["stock.warehouse"].create(
            {"name": "Zone Warehouse", "code": "ZWH"}
        )
        cls.east_7h, cls.east_11h, cls.east_15h = cls._create_schedules(
            [7.0, 11.0, 15.0]
        )
        cls.west_7h30, cls.west_10h45, cls.west_15h = cls._create_schedules(
            [7.5, 10.75, 15.0]
        )
        cls.zone_east = cls._create_zone(
            "East", cls.east_7h | cls.east_11h | cls.east_15h, cls.warehouse
        )
        cls.zone_west = cls._create_zone(
            "West", cls.west_7h30 | cls.west_10h45 | cls.west_15h, cls.warehouse
        )
        cls.customer = cls._create_customer(cls.zone_east | cls.zone_west)
        cls.product = cls.env["product.product"].create({"name": "Product"})

    @classmethod
    def _create_schedules(cls, hours):
        schedules = cls.env["delivery.schedule"]
        for hour in hours:
            schedules |= schedules.create(
                {"name": f"{hour}", "hour_from": hour, "hour_to": hour + 1.0}
            )
        return schedules

    @classmethod
    def _create_zone(cls, name, schedules, warehouse):
        return cls.env["partner.delivery.zone"].create(
            {
                "name": name,
                "delivery_schedule_ids": [Command.set(schedules.ids)],
                "warehouse_id": warehouse.id,
            }
        )

    @classmethod
    def _create_customer(cls, zones):
        return cls.env["res.partner"].create(
            {
                "name": "Customer",
                "partner_delivery_zone_ids": [
                    Command.create({"sequence": sequence, "delivery_zone_id": zone.id})
                    for sequence, zone in enumerate(zones)
                ],
            }
        )

    def _create_order(self, customer=None):
        return self.env["sale.order"].create(
            {
                "partner_id": (customer or self.customer).id,
                "order_line": [Command.create({"product_id": self.product.id})],
            }
        )

    def _assert_slot(self, order, zone, schedule, departure):
        self.assertEqual(order.delivery_zone_id, zone)
        self.assertEqual(order.delivery_schedule_id, schedule)
        self.assertEqual(order.scheduled_date, departure)

    @freeze_time("2026-06-09 06:00:00")
    def test_order_at_6h00_leaves_east_at_7h00(self):
        order = self._create_order()
        self._assert_slot(
            order, self.zone_east, self.east_7h, datetime(2026, 6, 9, 7, 0)
        )

    @freeze_time("2026-06-09 06:56:00")
    def test_order_within_cutoff_leaves_west_at_7h30(self):
        order = self._create_order()
        self._assert_slot(
            order, self.zone_west, self.west_7h30, datetime(2026, 6, 9, 7, 30)
        )

    @freeze_time("2026-06-09 07:10:00")
    def test_order_at_7h10_leaves_west_at_7h30(self):
        order = self._create_order()
        self._assert_slot(
            order, self.zone_west, self.west_7h30, datetime(2026, 6, 9, 7, 30)
        )

    @freeze_time("2026-06-09 10:00:00")
    def test_order_at_10h00_leaves_west_at_10h45(self):
        order = self._create_order()
        self._assert_slot(
            order, self.zone_west, self.west_10h45, datetime(2026, 6, 9, 10, 45)
        )

    @freeze_time("2026-06-09 14:30:00")
    def test_order_at_14h30_leaves_first_zone_at_15h00(self):
        order = self._create_order()
        self._assert_slot(
            order, self.zone_east, self.east_15h, datetime(2026, 6, 9, 15, 0)
        )

    def test_quotation_at_6h00_confirmed_at_10h00_leaves_west_at_10h45(self):
        with freeze_time("2026-06-09 06:00:00") as frozen:
            order = self._create_order()
            frozen.move_to("2026-06-09 10:00:00")
            order.action_confirm()
        self._assert_slot(
            order, self.zone_west, self.west_10h45, datetime(2026, 6, 9, 10, 45)
        )

    @freeze_time("2026-06-09 06:00:00")
    def test_manual_schedule_kept_at_confirmation(self):
        order = self._create_order()
        order.delivery_schedule_id = self.east_11h
        order.action_confirm()
        self._assert_slot(
            order, self.zone_east, self.east_11h, datetime(2026, 6, 9, 11, 0)
        )

    @freeze_time("2026-06-09 06:00:00")
    def test_order_takes_zone_warehouse(self):
        order = self._create_order()
        self.assertEqual(order.warehouse_id, self.warehouse)

    @freeze_time("2026-06-09 06:00:00")
    def test_picking_keeps_order_zone(self):
        order = self._create_order()
        order.action_confirm()
        picking = order.picking_ids
        picking.partner_id = self.env["res.partner"].create({"name": "Other"})
        self.assertEqual(picking.delivery_zone_id, order.delivery_zone_id)
