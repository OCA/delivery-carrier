# Copyright 2015 David BEAL @ Akretion
# Copyright 2021 ACSONE SA/NV
# License AGPL-3.0 or later (http://www.gnu.org/licenses/agpl.html).

{
    "name": "Delivery Carrier Label GLS",
    "summary": "GLS carrier label printing",
    "version": "20.0.1.0.0",
    "category": "Delivery",
    "website": "https://github.com/OCA/delivery-carrier",
    "author": "Acsone,Akretion,Odoo Community Association (OCA)",
    "license": "AGPL-3",
    "development_status": "Beta",
    "depends": [
        "delivery",
        "stock_delivery",
        # OCA/delivery-carrier
        "delivery_carrier_account",
    ],
    "data": [
        "security/groups.xml",
        "security/ir.access.csv",
        "data/ir_cron.xml",
        "data/product_product.xml",
        "data/carrier_account.xml",
        "data/delivery_carrier.xml",
        "data/stock_package_type.xml",
        "views/res_config_settings.xml",
        "views/delivery_carrier.xml",
        "views/delivery_report_gls.xml",
        "views/sale_order.xml",
        "views/stock_package.xml",
        "views/stock_picking.xml",
        "views/carrier_account.xml",
        "wizards/delivery_report_gls_wizard.xml",
        "report/report_delivery_report_gls.xml",
        "report/delivery_report_gls_view.xml",
    ],
    "installable": True,
    "application": False,
    "post_init_hook": "post_init_hook",
}
