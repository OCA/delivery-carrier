# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl.html).
{
    "name": "Delivery Carrier Account",
    "version": "20.0.1.0.0",
    "author": "Akretion,Odoo Community Association (OCA)",
    "maintainer": "Akretion",
    "category": "Delivery",
    "depends": [
        "stock_delivery",
    ],
    "website": "https://github.com/OCA/delivery-carrier",
    "data": [
        "security/ir.access.csv",
        "views/carrier_account.xml",
        "views/delivery_carrier.xml",
    ],
    "license": "AGPL-3",
    "installable": True,
    "auto_install": False,
}
