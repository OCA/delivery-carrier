This module extends the OCA **partner_delivery_schedule_zone** module to
assign a delivery zone, a delivery schedule and a departure date to sales
orders.

When the customer is chosen, the order takes the earliest reachable departure
among the delivery zones of the customer, the first zone winning ties, with the
warehouse of that zone. At confirmation, the slot is assigned again when it can
no longer be reached, given a configurable cutoff window. Deliveries keep the
zone of their order.
