from odoo import fields, models, _
from odoo.exceptions import AccessError, UserError

class TransactionReview(models.Model):
    _name = 'ff.transaction.review'
    _inherit = ['mail.thread']
    _description = 'Transaction Review'
    _order = 'id desc'

    name = fields.Char(required=True, readonly=True)
    document_model = fields.Selection([
        ('sale.order', 'Quotation'),
        ('purchase.order', 'Purchase Order'),
        ('account.move', 'Invoice'),
    ],
                                      required=True, readonly=True)
    document_id = fields.Integer(required=True, readonly=True)
    company_id = fields.Many2one('res.company', required=True, readonly=True, index=True)
    requester_id = fields.Many2one('res.users', required=True, readonly=True, index=True)
    reviewer_id = fields.Many2one('res.users', readonly=True)
    reviewed_at = fields.Datetime(readonly=True)
    fingerprint = fields.Char(required=True, readonly=True, index=True)
    risk_signature = fields.Char(required=True, readonly=True, index=True)
    findings = fields.Text(required=True, readonly=True)
    state = fields.Selection([('pending', 'Pending'), ('approved', 'Approved'), ('rejected', 'Rejected'),
                              ('obsolete', 'Obsolete')], default='pending', required=True, readonly=True, index=True)
    consumed = fields.Boolean(readonly=True)

    def _ff_action(self):
        self.ensure_one()
        return {'type': 'ir.actions.act_window', 'name': _('Transaction Review'),
                'res_model': self._name, 'res_id': self.id, 'view_mode': 'form', 'target': 'current'}

    def _ff_document(self):
        self.ensure_one()
        return self.env[self.document_model].browse(self.document_id).exists()

    def action_open_document(self):
        self.ensure_one()
        self.check_access('read')
        document = self._ff_document()
        if not document:
            raise UserError(_('The source document no longer exists.'))
        document.check_access('read')
        return {'type': 'ir.actions.act_window', 'res_model': document._name,
                'res_id': document.id, 'view_mode': 'form', 'target': 'current'}

    def _ff_decide(self, decision):
        self.ensure_one()
        self.check_access('read')
        if not self.env.user.has_group('ff_transaction_guard.group_approver'):
            raise AccessError(_('Only transaction approvers may decide a review.'))
        if self.company_id not in self.env.companies:
            raise AccessError(_('Switch to the company of this review.'))
        doc = self._ff_document()
        if doc:
            doc.check_access('read')
            doc._ff_guard_lock()
        self.env.cr.execute('SELECT id FROM ff_transaction_review WHERE id = %s FOR UPDATE', [self.id])
        self.invalidate_recordset(['state'])
        if self.state != 'pending':
            raise UserError(_('This review has already been decided.'))
        if (not doc or not doc._ff_guard_applicable() or doc._ff_guard_snapshot() != self.fingerprint
                or doc._ff_guard_risk_signature(doc._ff_guard_findings()) != self.risk_signature):
            decision = 'obsolete'
        self.sudo().write({'state': decision, 'reviewer_id': self.env.uid, 'reviewed_at': fields.Datetime.now()})
        self.env['mail.activity'].sudo().search([
            ('res_model', '=', self._name), ('res_id', '=', self.id),
            ('date_done', '=', False),
        ]).unlink()
        message = {'approved': _('Transaction approved. You may confirm it.'),
                   'rejected': _('Transaction rejected. Correct it before submitting again.'),
                   'obsolete': _('Transaction changed or is no longer pending. Submit a new review if needed.')}[decision]
        self.sudo().message_post(body=message, partner_ids=self.requester_id.partner_id.ids,
                                 subtype_xmlid='mail.mt_note')
        return self._ff_action()

    def action_approve(self):
        return self._ff_decide('approved')

    def action_reject(self):
        return self._ff_decide('rejected')
