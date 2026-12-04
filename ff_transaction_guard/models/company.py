from math import isfinite

from odoo import api, fields, models, _
from odoo.exceptions import ValidationError

class ResCompany(models.Model):
    _inherit = 'res.company'

    ff_guard_enabled = fields.Boolean(string='Transaction Guard', default=False)
    # Keep the original technical field for upgrade compatibility. It is now
    # the sales/customer-invoice limit; purchases use the dedicated field.
    ff_guard_limit = fields.Monetary(
        string='Sales approval limit', currency_field='currency_id',
        help='Company currency. Zero disables the sales amount limit.'
    )
    ff_guard_purchase_limit = fields.Monetary(
        string='Purchase approval limit', currency_field='currency_id',
        help='Company currency. Zero disables the purchase amount limit.'
    )
    ff_guard_check_quantity = fields.Boolean(string='Check quantity deviations', default=True)
    ff_guard_check_price = fields.Boolean(string='Check price deviations', default=True)
    ff_guard_quantity_factor = fields.Float(string='Quantity deviation factor', default=3.0)
    ff_guard_price_factor = fields.Float(string='Price deviation factor', default=3.0)
    # Retained for compatibility with databases upgraded from previous releases.
    ff_guard_factor = fields.Float(string='Deviation factor', default=3.0)
    ff_guard_minimum = fields.Integer(string='Minimum historical samples', default=5)

    @api.constrains(
        'ff_guard_limit', 'ff_guard_purchase_limit', 'ff_guard_factor',
        'ff_guard_quantity_factor', 'ff_guard_price_factor', 'ff_guard_minimum',
    )
    def _check_ff_guard_policy(self):
        for company in self:
            if (not isfinite(company.ff_guard_limit)
                    or not isfinite(company.ff_guard_purchase_limit)
                    or not isfinite(company.ff_guard_quantity_factor)
                    or not isfinite(company.ff_guard_price_factor)
                    or company.ff_guard_limit < 0
                    or company.ff_guard_purchase_limit < 0
                    or company.ff_guard_quantity_factor <= 1
                    or company.ff_guard_price_factor <= 1
                    or not 3 <= company.ff_guard_minimum <= 50):
                raise ValidationError(_('Set a non-negative limit, a factor greater than one and 3 to 50 samples.'))

class ResConfigSettings(models.TransientModel):
    _inherit = 'res.config.settings'

    ff_guard_enabled = fields.Boolean(related='company_id.ff_guard_enabled', readonly=False)
    ff_guard_limit = fields.Monetary(related='company_id.ff_guard_limit', readonly=False, currency_field='ff_guard_currency_id')
    ff_guard_purchase_limit = fields.Monetary(
        related='company_id.ff_guard_purchase_limit', readonly=False, currency_field='ff_guard_currency_id'
    )
    ff_guard_check_quantity = fields.Boolean(related='company_id.ff_guard_check_quantity', readonly=False)
    ff_guard_check_price = fields.Boolean(related='company_id.ff_guard_check_price', readonly=False)
    ff_guard_quantity_factor = fields.Float(related='company_id.ff_guard_quantity_factor', readonly=False)
    ff_guard_price_factor = fields.Float(related='company_id.ff_guard_price_factor', readonly=False)
    ff_guard_minimum = fields.Integer(related='company_id.ff_guard_minimum', readonly=False)
    ff_guard_currency_id = fields.Many2one(
        'res.currency', related='company_id.currency_id', readonly=True, string='Guard currency'
    )
