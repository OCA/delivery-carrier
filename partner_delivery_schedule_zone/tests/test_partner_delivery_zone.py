# Copyright 2026 ACSONE SA/NV (<http://acsone.eu>)
# License AGPL-3.0 or later (http://www.gnu.org/licenses/agpl.html).


from odoo import Command
from odoo.tests import tagged
from odoo.tools.safe_eval import safe_eval

from .common import DeliveryZoneScheduleCommon


@tagged("post_install", "-at_install")
class TestPartnerDeliveryZone(DeliveryZoneScheduleCommon):
    def test_zone_has_schedules(self):
        """A zone can have multiple schedules linked."""
        self.assertIn(self.schedule_8h, self.delivery_zone_a.delivery_schedule_ids)
        self.assertIn(self.schedule_14h, self.delivery_zone_a.delivery_schedule_ids)

    def test_zone_without_schedules(self):
        """A zone can exist without schedules."""
        self.assertFalse(self.zone_empty.delivery_schedule_ids)

    def test_schedule_shared_across_zones(self):
        """A single schedule can be linked to multiple zones."""
        zone2 = self.env["partner.delivery.zone"].create(
            {
                "name": "Multi-schedule Zone 2",
                "code": "MSZ2",
                "delivery_schedule_ids": [
                    (4, self.schedule_8h.id),
                    (4, self.schedule_sat.id),
                ],
            }
        )
        self.assertIn(self.schedule_8h, self.delivery_zone_a.delivery_schedule_ids)
        self.assertIn(self.schedule_8h, zone2.delivery_schedule_ids)

    def test_add_schedule_to_existing_zone(self):
        """Schedules can be added to an existing zone."""
        self.delivery_zone_b.write(
            {"delivery_schedule_ids": [(4, self.schedule_14h.id)]}
        )
        self.assertIn(self.schedule_14h, self.delivery_zone_b.delivery_schedule_ids)

    def test_remove_schedule_from_zone(self):
        """Schedules can be removed from a zone."""
        self.delivery_zone_a.write(
            {"delivery_schedule_ids": [(3, self.schedule_8h.id)]}
        )
        self.assertNotIn(self.schedule_8h, self.delivery_zone_a.delivery_schedule_ids)
        self.assertIn(self.schedule_14h, self.delivery_zone_a.delivery_schedule_ids)

    def test_customer_zone_starts_with_zone_schedules(self):
        """A customer zone gets the schedules of its zone."""
        self.partner.partner_delivery_zone_ids = [
            Command.create({"delivery_zone_id": self.delivery_zone_a.id})
        ]
        self.assertEqual(
            self.partner.partner_delivery_zone_ids.delivery_schedule_ids,
            self.delivery_zone_a.delivery_schedule_ids,
        )

    def test_schedule_domain_from_zone_id(self):
        """The web client evaluates the domain with the zone id, not a record."""
        domain = safe_eval(
            self.env["res.partner.delivery.zone"]
            ._fields["delivery_schedule_ids"]
            .domain,
            {"delivery_zone_id": self.delivery_zone_a.id},
        )
        self.assertEqual(
            self.env["delivery.schedule"].search(domain),
            self.delivery_zone_a.delivery_schedule_ids,
        )
