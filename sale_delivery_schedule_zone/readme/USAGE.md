To use this module:

1.  Configure the delivery zones, their schedules and their warehouse in
    *Inventory \> Configuration \> Delivery Zones*.
2.  On each customer, list its delivery zones in order of preference.
3.  Go to *Settings \> General Settings \> Inventory* and set the
    **Departure Cutoff** (in minutes): a departure closer than this window is
    not reachable.
4.  Create a sales order: the **Delivery Zone** and **Delivery Schedule** are
    filled with the earliest reachable departure. A schedule chosen by hand is
    kept at confirmation while it can still be reached.
