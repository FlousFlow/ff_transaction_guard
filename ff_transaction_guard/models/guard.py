import hashlib
import json
from datetime import timedelta

from odoo import api, fields, models, _
from odoo.exceptions import UserError
from .policy import anomaly

class TransactionGuard(models.AbstractModel):
    _name = 'ff.transaction.guard.mixin'
    _description = 'Transaction guard'

    ff_guard_available = fields.Boolean(compute='_compute_ff_guard_available')

    def _compute_ff_guard_available(self):
        for doc in self:
            doc.ff_guard_available = doc._ff_guard_applicable()

    def _ff_guard_kind(self):
        if self._name == 'sale.order':
            return 'sale'
        if self._name == 'purchase.order':
            return 'purchase'
        return 'invoice'

    def _ff_guard_amount_limit(self):
        """Return the configured limit for this document's business flow."""
        company = self.company_id.sudo()
        if self._ff_guard_kind() == 'purchase' or (
                self._name == 'account.move' and self.move_type == 'in_invoice'):
            return company.ff_guard_purchase_limit
        return company.ff_guard_limit

    def _ff_guard_applicable(self):
        self.ensure_one()
        if not self.company_id.sudo().ff_guard_enabled:
            return False
        if self._name in ('sale.order', 'purchase.order'):
            return self.state in ('draft', 'sent')
        return (self.state == 'draft' and self.move_type in ('out_invoice', 'in_invoice')
                and not ('pos_order_ids' in self._fields and self.sudo().pos_order_ids))

    def _ff_guard_lines(self):
        self.ensure_one()
        kind = self._ff_guard_kind()
        lines = self.order_line if kind in ('sale', 'purchase') else self.invoice_line_ids
        return lines.filtered(lambda l: l.product_id and l.display_type in (False, 'product')
                              and not ('is_downpayment' in l._fields and l.is_downpayment))

    def _ff_guard_qty(self, line):
        if self._ff_guard_kind() == 'sale':
            return line.product_uom_qty
        if self._ff_guard_kind() == 'purchase':
            return line.product_qty
        return line.quantity

    def _ff_guard_snapshot(self):
        self.ensure_one()
        kind = self._ff_guard_kind()
        company = self.company_id.sudo()
        all_lines = self.order_line if kind in ('sale', 'purchase') else self.invoice_line_ids
        rows = []
        for line in all_lines.sorted('id'):
            tax_field = 'tax_ids' if 'tax_ids' in line._fields else 'tax_id'
            if 'product_uom_id' in line._fields:
                uom_field = 'product_uom_id'
            elif 'uom_id' in line._fields:
                uom_field = 'uom_id'
            else:
                uom_field = 'product_uom'
            rows.append([line.id, line.product_id.id, line.name, line.display_type,
                         line[uom_field].id, self._ff_guard_qty(line), line.price_unit,
                         line.discount, sorted(line[tax_field].ids), line.price_subtotal,
                         line.account_id.id if 'account_id' in line._fields else None,
                         line.analytic_distribution if 'analytic_distribution' in line._fields else None])
        if kind == 'sale':
            payment_term_id = self.payment_term_id.id
            commercial_reference = self.pricelist_id.id
            document_date = self.date_order
        elif kind == 'purchase':
            payment_term_id = self.payment_term_id.id
            commercial_reference = self.partner_ref or ''
            document_date = self.date_order
        else:
            payment_term_id = self.invoice_payment_term_id.id
            commercial_reference = self.journal_id.id
            document_date = self.invoice_date
        payload = [self._name, self.id, company.id, self.partner_id.id, self.currency_id.id,
                   self.amount_total, rows, company.ff_guard_enabled,
                   company.ff_guard_limit, company.ff_guard_purchase_limit,
                   company.ff_guard_check_quantity, company.ff_guard_check_price,
                   company.ff_guard_quantity_factor, company.ff_guard_price_factor,
                   company.ff_guard_minimum,
                   self.fiscal_position_id.id,
                   payment_term_id, commercial_reference, str(document_date),
                   None if kind in ('sale', 'purchase') else str(self.date)]
        return hashlib.sha256(json.dumps(payload, sort_keys=True, default=str).encode()).hexdigest()

    def _ff_guard_history(self, line):
        self.ensure_one()
        kind = self._ff_guard_kind()
        cutoff = fields.Date.context_today(self) - timedelta(days=365)
        if kind == 'sale':
            parent, date_field, model_name = 'order_id', 'date_order', 'sale.order.line'
            state_domain = ('=', 'sale')
            qty_name, uom_field = 'product_uom_qty', 'product_uom_id'
        elif kind == 'purchase':
            parent, date_field, model_name = 'order_id', 'date_order', 'purchase.order.line'
            state_domain = ('in', ('purchase', 'done'))
            qty_name, uom_field = 'product_qty', 'uom_id'
        else:
            parent, date_field, model_name = 'move_id', 'invoice_date', 'account.move.line'
            state_domain = ('=', 'posted')
            qty_name, uom_field = 'quantity', 'product_uom_id'
        domain = [(parent + '.company_id', '=', self.company_id.id),
                  (parent + '.currency_id', '=', self.currency_id.id),
                  (parent, '!=', self.id),
                  (parent + '.state', state_domain[0], state_domain[1]),
                  (parent + '.' + date_field, '>=', cutoff),
                  ('product_id', '=', line.product_id.id),
                  (uom_field, '=', line[uom_field].id)]
        Model = self.env[model_name].sudo()
        if 'is_downpayment' in Model._fields:
            domain.append(('is_downpayment', '=', False))
        if kind == 'invoice':
            domain += [('move_id.move_type', '=', self.move_type), ('display_type', '=', 'product')]
            if 'pos_order_ids' in self._fields:
                domain.append(('move_id.pos_order_ids', '=', False))
        else:
            domain.append(('display_type', '=', False))
        history = Model.search(domain, order='id desc', limit=100)
        # Same product, currency and exact UoM; no confidential cross-company history.
        quantities, prices = [], []
        for old in history:
            qty = old[qty_name]
            if qty > 0:
                quantities.append(qty)
                if old.price_subtotal > 0:
                    prices.append(old.price_subtotal / qty)
        return quantities, prices

    def _ff_guard_findings(self):
        self.ensure_one()
        company = self.company_id.sudo()
        if not self._ff_guard_applicable():
            return []
        findings = []
        amount_limit = self._ff_guard_amount_limit()
        if self._name in ('sale.order', 'purchase.order', 'account.move') and amount_limit > 0:
            date = (self.invoice_date or self.date if self._name == 'account.move'
                    else fields.Date.context_today(self))
            total = abs(self.currency_id._convert(self.amount_total, company.currency_id, company, date))
            if company.currency_id.compare_amounts(total, amount_limit) > 0:
                findings.append(('limit', _('Document total exceeds the configured approval limit.')))
        for line in self._ff_guard_lines():
            qty = self._ff_guard_qty(line)
            if qty <= 0:
                continue
            quantities, prices = self._ff_guard_history(line)
            checks = [
                ('qty', _('Quantity'), qty, quantities,
                 company.ff_guard_check_quantity, company.ff_guard_quantity_factor),
                ('price', _('Net unit price'), line.price_subtotal / qty, prices,
                 company.ff_guard_check_price, company.ff_guard_price_factor),
            ]
            for key, label, value, samples, enabled, factor in checks:
                if not enabled:
                    continue
                hit = anomaly(value, samples, company.ff_guard_minimum, factor)
                if hit:
                    # Keep historical benchmarks private from ordinary sales users.
                    findings.append((f'{line.id}:{key}', _('%(product)s: unusual %(metric)s (%(value)s).',
                                      product=line.product_id.display_name, metric=label, value=round(value, 4))))
        return findings

    def _ff_guard_risk_signature(self, findings):
        return hashlib.sha256(json.dumps(sorted(key for key, _message in findings)).encode()).hexdigest()

    def _ff_guard_review_domain(self, findings):
        self.ensure_one()
        return [('document_model', '=', self._name), ('document_id', '=', self.id),
                ('company_id', '=', self.company_id.id), ('fingerprint', '=', self._ff_guard_snapshot()),
                ('risk_signature', '=', self._ff_guard_risk_signature(findings))]

    def _ff_guard_lock(self):
        # Serialize approvals and native confirmation against the same parent.
        if not self:
            return
        table = {'sale.order': 'sale_order', 'purchase.order': 'purchase_order'}.get(self._name, 'account_move')
        self.env.cr.execute('SELECT id FROM ' + table + ' WHERE id IN %s ORDER BY id FOR UPDATE', [tuple(self.ids)])

    def _ff_guard_check(self):
        approvals = self.env['ff.transaction.review'].sudo().browse()
        self._ff_guard_lock()
        for doc in self:
            findings = doc._ff_guard_findings()
            if not findings:
                continue
            review = approvals.search(doc._ff_guard_review_domain(findings) + [
                ('state', '=', 'approved'), ('consumed', '=', False)], limit=1)
            if not review:
                raise UserError(_('Transaction requires approval. Save it and click Request Review.\n%s',
                                  '\n'.join(message for _key, message in findings)))
            approvals |= review
        return approvals

    def action_ff_guard_request(self):
        self.ensure_one()
        self.check_access('write')
        self._ff_guard_lock()
        findings = self._ff_guard_findings()
        if not findings:
            raise UserError(_('No anomaly or amount limit requiring review was detected.'))
        Model = self.env['ff.transaction.review'].sudo()
        domain = self._ff_guard_review_domain(findings)
        review = Model.search(domain + [('state', 'in', ('pending', 'approved')),
                                        ('consumed', '=', False)], limit=1)
        if not review:
            if Model.search_count(domain + [('state', '=', 'rejected')], limit=1):
                raise UserError(_('This transaction was rejected. Correct the document before requesting review again.'))
            review = Model.create({
                'name': self.display_name,
                'document_model': self._name, 'document_id': self.id,
                'company_id': self.company_id.id, 'requester_id': self.env.uid,
                'fingerprint': self._ff_guard_snapshot(), 'risk_signature': self._ff_guard_risk_signature(findings), 'findings': '\n'.join(message for _key, message in findings),
            })
            group = self.env.ref('ff_transaction_guard.group_approver').sudo()
            recipients = group.all_user_ids.filtered(
                lambda u: u.active and not u.share and self.company_id in u.company_ids)
            review.message_post(body=_('A transaction requires review.'), partner_ids=recipients.partner_id.ids,
                                subtype_xmlid='mail.mt_note')
            # Odoo does not create an inbox notification when the addressed
            # partner is also the message author. Activities keep the pending
            # review visible in the standard systray for every approver.
            activity_type = self.env.ref('mail.mail_activity_data_todo', raise_if_not_found=False)
            review_model_id = self.env['ir.model']._get_id('ff.transaction.review')
            if activity_type and review_model_id:
                activities = self.env['mail.activity'].sudo()
                for approver in recipients:
                    if not activities.search_count([
                        ('res_model_id', '=', review_model_id), ('res_id', '=', review.id),
                        ('user_id', '=', approver.id), ('date_done', '=', False),
                    ]):
                        activities.create({
                            'activity_type_id': activity_type.id,
                            'res_model_id': review_model_id,
                            'res_id': review.id,
                            'user_id': approver.id,
                            'summary': _('Transaction approval required'),
                            'note': _('Review and approve or reject this transaction.'),
                            'date_deadline': fields.Date.context_today(self),
                        })
        # A different employee may have submitted this document. Do not expose their review.
        if review.requester_id.id != self.env.uid and not self.env.user.has_group('ff_transaction_guard.group_approver'):
            raise UserError(_('A review has already been submitted for this transaction.'))
        return review._ff_action()

class SaleOrder(models.Model):
    _name = 'sale.order'
    _inherit = ['sale.order', 'ff.transaction.guard.mixin']

    def action_confirm(self):
        approvals = self._ff_guard_check()
        result = super().action_confirm()
        for review in approvals:
            if self.browse(review.document_id).state == 'sale':
                review.write({'consumed': True})
        return result

class AccountMove(models.Model):
    _name = 'account.move'
    _inherit = ['account.move', 'ff.transaction.guard.mixin']

    def _post(self, soft=True):
        approvals = self._ff_guard_check()
        result = super()._post(soft=soft)
        for review in approvals:
            if self.browse(review.document_id).state == 'posted':
                review.write({'consumed': True})
        return result

class PurchaseOrder(models.Model):
    _name = 'purchase.order'
    _inherit = ['purchase.order', 'ff.transaction.guard.mixin']

    def button_confirm(self):
        approvals = self._ff_guard_check()
        result = super().button_confirm()
        for review in approvals:
            order = self.browse(review.document_id)
            if order.state in ('to approve', 'purchase', 'done'):
                review.write({'consumed': True})
        return result
