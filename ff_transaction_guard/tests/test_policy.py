from odoo.tests import TransactionCase, tagged
from ..models.policy import anomaly

@tagged('post_install', '-at_install')
class TestPolicy(TransactionCase):
    def test_vendor_bill_is_guarded(self):
        company = self.env.company
        company.ff_guard_enabled = True
        bill = self.env['account.move'].new({
            'company_id': company.id,
            'move_type': 'in_invoice',
            'state': 'draft',
        })
        self.assertTrue(bill._ff_guard_applicable())

    def test_vendor_credit_note_is_not_guarded(self):
        company = self.env.company
        company.ff_guard_enabled = True
        credit = self.env['account.move'].new({
            'company_id': company.id,
            'move_type': 'in_refund',
            'state': 'draft',
        })
        self.assertFalse(credit._ff_guard_applicable())

    def test_purchase_order_is_guarded(self):
        company = self.env.company
        company.ff_guard_enabled = True
        order = self.env['purchase.order'].new({
            'company_id': company.id,
            'state': 'draft',
        })
        self.assertTrue(order._ff_guard_applicable())

    def test_sales_and_purchase_limits_are_separate(self):
        company = self.env.company
        company.ff_guard_enabled = True
        company.ff_guard_limit = 1000
        company.ff_guard_purchase_limit = 2000
        sale = self.env['sale.order'].new({'company_id': company.id, 'state': 'draft'})
        purchase = self.env['purchase.order'].new({'company_id': company.id, 'state': 'draft'})
        self.assertEqual(sale._ff_guard_amount_limit(), 1000)
        self.assertEqual(purchase._ff_guard_amount_limit(), 2000)

    def test_quantity_typo(self):
        self.assertEqual(anomaly(1000, [90, 100, 100, 110, 105]), (100, 5))
    def test_price_typo(self):
        self.assertEqual(anomaly(10000, [1000] * 5), (1000, 5))
    def test_normal(self):
        self.assertIsNone(anomaly(1200, [1000] * 5))
    def test_small_history(self):
        self.assertIsNone(anomaly(10000, [1000] * 4))
    def test_low_value(self):
        self.assertEqual(anomaly(100, [1000] * 5), (1000, 5))
    def test_outlier_resistance(self):
        self.assertEqual(anomaly(10000, [1000, 1000, 1000, 1000, 100000]), (1000, 5))

    def test_quantity_and_price_can_be_enabled_independently(self):
        company = self.env.company
        company.ff_guard_enabled = True
        company.ff_guard_check_quantity = False
        company.ff_guard_check_price = True
        company.ff_guard_quantity_factor = 2.0
        company.ff_guard_price_factor = 4.0
        self.assertFalse(company.ff_guard_check_quantity)
        self.assertTrue(company.ff_guard_check_price)
        self.assertEqual(company.ff_guard_quantity_factor, 2.0)
        self.assertEqual(company.ff_guard_price_factor, 4.0)
