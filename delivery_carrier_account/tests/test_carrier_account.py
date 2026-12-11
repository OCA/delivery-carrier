from odoo.tests import tagged

from odoo.addons.base.tests.common import BaseCommon


@tagged("post_install", "-at_install")
class TestCarrierAccount(BaseCommon):
    # groups matching the ir.access records the test goes through:
    # carrier.account CRUD requires the stock manager group, while the
    # delivery.carrier and product creations require the sale and product
    # manager groups from the core modules.
    _test_user_groups = (
        "stock.group_stock_manager",
        "sales_team.group_sale_manager",
        "product.group_product_manager",
    )

    def test_get_carrier_account(self):
        """Test finding the correct account for a picking"""
        account = self.env["carrier.account"].create(
            {
                "name": "Account",
                "account": "account",
                "password": "password",
                "delivery_type": "base_on_rule",
                "sequence": 1,
            }
        )
        product = self.env["product.product"].create(
            {"name": "Test Carrier Product", "type": "service"}
        )
        carrier = self.env["delivery.carrier"].create(
            {
                "name": "Test Carrier",
                "product_id": product.id,
                "delivery_type": "base_on_rule",
            }
        )
        carrier.write({"carrier_account_id": account.id})
        pick = self.env["stock.picking"].new(
            {
                "carrier_id": carrier.id,
                "company_id": self.env.user.company_id.id,
            }
        )

        picking_account = pick._get_carrier_account()
        self.assertEqual(picking_account, account)

    def test_get_selection_delivery_type(self):
        """Test that the delivery type selection is correctly fetched"""
        carrier_account = self.env["carrier.account"].create(
            {
                "name": "Test Account",
                "account": "test_account",
                "password": "test_password",
                "delivery_type": "base_on_rule",
                "sequence": 1,
            }
        )
        selection = carrier_account._get_selection_delivery_type()
        self.assertIn("base_on_rule", [item[0] for item in selection])
