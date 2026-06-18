# Copyright 2026 ACSONE SA/NV
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).

from datetime import timedelta

from odoo import api, fields, models


class SaleOrder(models.Model):
    _inherit = "sale.order"

    delivery_zone_id = fields.Many2one(
        compute="_compute_delivery_zone_id",
        store=True,
        readonly=False,
        precompute=True,
    )
    available_delivery_schedule_ids = fields.Many2many(
        comodel_name="delivery.schedule",
        compute="_compute_available_delivery_schedule_ids",
    )
    delivery_schedule_id = fields.Many2one(
        comodel_name="delivery.schedule",
        compute="_compute_delivery_zone_id",
        store=True,
        readonly=False,
        precompute=True,
        copy=False,
        help="Schedule time slot assigned to this order.",
        domain="[('id', 'in', available_delivery_schedule_ids)]",
    )
    scheduled_date = fields.Datetime(
        compute="_compute_scheduled_date",
        store=True,
        readonly=False,
        precompute=True,
        copy=False,
        help="Concrete departure date/time of the assigned schedule.",
    )
    cutoff_time = fields.Datetime(
        compute="_compute_cutoff_time",
        help="Last moment to confirm so the order makes its scheduled departure.",
    )

    @api.depends("delivery_zone_id")
    def _compute_warehouse_id(self):
        result = super()._compute_warehouse_id()
        for order in self:
            zone_warehouse = order.delivery_zone_id.warehouse_id
            if zone_warehouse and order.state in ("draft", "sent"):
                order.warehouse_id = zone_warehouse
        return result

    @api.depends("partner_shipping_id")
    def _compute_delivery_zone_id(self):
        result = super()._compute_delivery_zone_id()
        for order in self:
            zone, schedule, __ = order._get_next_delivery_slot()
            order.delivery_zone_id = zone
            order.delivery_schedule_id = schedule
        return result

    @api.depends("delivery_zone_id", "partner_shipping_id")
    def _compute_available_delivery_schedule_ids(self):
        for order in self:
            partner_zones = order._get_delivery_partner().partner_delivery_zone_ids
            partner_zone = partner_zones.filtered_domain(
                [("delivery_zone_id", "=", order.delivery_zone_id.id)]
            )[:1]
            order.available_delivery_schedule_ids = (
                partner_zone.delivery_schedule_ids
                if partner_zone
                else order.delivery_zone_id.delivery_schedule_ids
            )

    @api.onchange("delivery_zone_id", "partner_shipping_id")
    def _onchange_delivery_zone_partner(self):
        self._compute_available_delivery_schedule_ids()
        if self.delivery_schedule_id not in self.available_delivery_schedule_ids:
            self.delivery_schedule_id = False

    @api.depends("delivery_schedule_id")
    def _compute_scheduled_date(self):
        for order in self:
            __, departure = order.delivery_schedule_id.get_next_schedule(
                from_date=order._get_delivery_reachable_date()
            )
            order.scheduled_date = departure

    @api.depends("scheduled_date")
    def _compute_cutoff_time(self):
        for order in self:
            minutes = order.company_id.delivery_cutoff_minutes
            order.cutoff_time = (
                order.scheduled_date - timedelta(minutes=minutes)
                if order.scheduled_date
                else False
            )

    def _get_delivery_partner(self):
        self.ensure_one()
        shipping_partner = self.partner_shipping_id
        if shipping_partner.type == "delivery":
            return shipping_partner
        return shipping_partner.commercial_partner_id

    def _get_delivery_reachable_date(self):
        """Earliest departure still reachable once the cutoff is taken into account."""
        self.ensure_one()
        company = self.company_id or self.env.company
        cutoff = timedelta(minutes=company.delivery_cutoff_minutes)
        return fields.Datetime.now() + cutoff

    def _get_next_delivery_slot(self):
        """Zone, schedule and departure of the earliest reachable departure.

        Customer zones are scanned in their order, so the first zone wins ties.
        """
        self.ensure_one()
        reachable_date = self._get_delivery_reachable_date()
        best_zone = self.env["partner.delivery.zone"]
        best_schedule = self.env["delivery.schedule"]
        best_departure = False
        for partner_zone in self._get_delivery_partner().partner_delivery_zone_ids:
            schedule, departure = partner_zone.delivery_schedule_ids.get_next_schedule(
                from_date=reachable_date
            )
            if departure and (not best_departure or departure < best_departure):
                best_zone = partner_zone.delivery_zone_id
                best_schedule = schedule
                best_departure = departure
        return best_zone, best_schedule, best_departure

    def _assign_delivery_schedule(self, force=False):
        """Assign the next reachable slot to orders whose slot is no longer reachable.

        With ``force=True`` every order is re-assigned.
        """
        now = fields.Datetime.now()
        orders = (
            self
            if force
            else self.filtered(
                lambda order: not order.cutoff_time or order.cutoff_time < now
            )
        )
        for order in orders:
            zone, schedule, departure = order._get_next_delivery_slot()
            if schedule:
                order.write(
                    {
                        "delivery_zone_id": zone.id,
                        "delivery_schedule_id": schedule.id,
                        "scheduled_date": departure,
                    }
                )

    def _action_confirm(self):
        """Assign a departure slot before the standard confirmation runs."""
        self._assign_delivery_schedule()
        return super()._action_confirm()
