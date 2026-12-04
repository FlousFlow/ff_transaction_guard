# Flous Flow Transaction Guard

Transaction Guard is an Odoo 20 Community addon that routes unusual sales,
purchase, and invoice transactions through a controlled approval workflow.
It is an independent addon: it does not modify Odoo core and it does not
require an external service.

## Features

- Guards sales orders and purchase orders before confirmation.
- Guards posted customer invoices and vendor bills before posting.
- Detects unusual positive quantities and net unit prices using a rolling
  historical median for the same company, product, currency, and unit of
  measure.
- Applies separate company-currency approval limits to sales/customer invoices
  and purchases/vendor bills.
- Lets each company enable quantity and net unit price checks independently,
  with a separate deviation factor for each metric.
- Creates an approval snapshot so changes to a document or policy invalidate
  an old approval.
- Provides separate requester and approver permissions, review menus, chatter
  messages, and standard Odoo activities for pending approvals.
- Includes Arabic translations for the user-facing workflow and settings.
- Provides a standalone Transaction Guard application menu with Settings,
  My Reviews, and Reviews for approvers.

The addon intentionally does not guard point-of-sale orders or POS-linked
invoices. POS validates and pays an order in one client-side flow, so it needs
a dedicated cashier/manager approval interaction rather than the save-and-
request-review workflow used by backend documents. Refunds/credit notes, down
payments, zero or negative values, and transactions using unlike currencies or
units of measure are also outside the scope.

## Requirements

- Odoo 20 Community
- Python and PostgreSQL versions supported by Odoo 20
- Odoo modules: `base_setup`, `sale_management`, `purchase`, `account`, and
  `mail`

## Installation

1. Copy `ff_transaction_guard` into an Odoo addons path.
2. Restart the Odoo server and update the Apps list.
3. Install **Flous Flow Transaction Guard** from Apps.
4. Assign the native Odoo document permissions required by each reviewer and
   assign the **Transaction Guard / Approver** role to users who can approve.

## Configuration

Open **Transaction Guard → Settings**. Configuration is company-specific:

- Enable Transaction Guard.
- Set the **Sales approval limit** for sales orders and customer invoices.
- Set the **Purchase approval limit** for purchase orders and vendor bills.
  A value of `0` disables the corresponding amount-limit check.
- Set the deviation factor to a value greater than `1` (default `3`).
- Enable quantity checks, price checks, or both. Each check has its own factor
  (default `3`) to define how far a value may differ from its historical median.
- Set the minimum historical sample count from `3` to `50` (default `5`).

The settings page explains the effect of each value. Invalid values are
rejected with a translated validation message.

## Workflow

1. A user confirms a sales or purchase order, or posts a customer/vendor bill.
2. If the document exceeds a policy, Odoo asks the user to save it and click
   **Request Review**.
3. An approver opens the review from **Transaction Guard → Reviews**, or from
   the standard Odoo Activities menu, then approves or rejects it.
4. The requester is notified. After approval, the document can be confirmed or
   posted. Any material document or policy change requires a new review.

An approver may approve their own request when the user has the approver role,
but the review request is still required. The module never grants native
sales, purchase, or accounting permissions; those remain controlled by Odoo
access groups.

## Security and limitations

Review records are read-only to ordinary users except for their own requests;
approvers can review records in their company. The guard is a pre-confirmation
and pre-posting control. It is not a protection against direct SQL, custom
state changes, already-confirmed documents, or every possible human error.
Test the module with your company-specific permissions, currencies, units of
measure, multi-company rules, and concurrent editing before production use.

## Testing

Run the module tests from the Odoo source directory:

```bash
python3 odoo-bin -d <test_db> -i ff_transaction_guard \
  --test-enable --test-tags /ff_transaction_guard --stop-after-init
```

Before release, verify installation, upgrade, uninstall, Arabic translation,
sales and purchase flows, customer and vendor bills, separate sales and
purchase limits, approvals, rejection, notifications, permissions,
multi-company behavior, and concurrent edits. POS checkout approval requires a
separate POS-specific flow and is not enabled by this addon version.

## License

LGPL-3. See the Odoo license terms and the manifest for the declared license.
