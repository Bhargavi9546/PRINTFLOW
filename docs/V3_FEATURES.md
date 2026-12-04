# PrintFlow AI v3: Operations Features

No new Python or npm packages. The invoice PDF writer is built in (pure Python), so nothing new can be blocked by Windows Application Control.

## Demo logins (after `python -m app.seed`)
| Login | Password | Role |
|---|---|---|
| `owner` | `owner123` | Owner, Sri Lakshmi Printers |
| `manager` | `manager123` | Manager (approvals, payments, schedule, suppliers, insights) |
| `orders` | `orders123` | Order Staff (orders, customers, payments, artwork review) |
| `staff` | `staff123` | Production Staff (production tasks, stock, receive purchases) |
| `saiowner`, `abcowner` | `owner123` | Owners of the other sample shops |
| `demo@printflow.test` | `demo1234` | Customer |

## 1. Artwork pre-flight
- PDF, PNG and JPG only. The file extension and the file's actual content (signature bytes) must match. Max 15 MB.
- Each check is labelled **Error**, **Warning**, **Passed** or **Not checked**, with a "How to fix" tip.
- Checks: resolution at the ordered size, colour mode, proportions, PDF page size vs ordered size plus 3 mm bleed, live text within 3 mm of the trim edge (PDF), low-resolution images inside PDFs.
- Customers can **replace** the file: each upload is a new version, and older versions are kept and marked "Replaced".
- Owner, Manager or Order Staff do a **manual review** (Approve artwork / Request changes, with a note sent to the customer).
- The system never says a file is print-ready, and never edits customer files.
- If PyMuPDF can't load on the server, PDF checks show "Not checked" and are never reported as passed.

## 2. Invoices and payments
- An invoice is created automatically when an order is approved. Number format: `INV-<shop>-<year>-0001`.
- Shop details and customer details are saved on the invoice as they were at that moment.
- **Discount** lowers the taxable amount; **delivery charge** is added and taxed. GST is shown only if the shop's tax % is above 0.
- Payment history: advance / partial / final / refund. Every entry records the method, an optional reference, who recorded it, and when.
- Status is calculated: **Pending → Partially Paid → Paid**, or **Refunded**.
- The server blocks overpayments and refunds larger than the amount paid. Only the owner can record refunds.
- PDF download for both owner and customer, and each customer can only download their own.
- **Online payment is not connected.** `payment_records` has `provider`, `reference` and `verified` fields so a gateway can be added later. Nothing is ever marked paid because someone clicked a button. No card or UPI secrets are stored.

## 3. Live tracking
- Built from the existing order status and status history; there is no second status system.
- One new status: **Delivered**. Each order is **pickup** or **delivery** (chosen at approval).
- Pickup orders never show the "out for delivery" or "delivered" stages. Stages an order skipped are hidden.
- Every step shows when it happened and who did it. Customers can only view; they can't change statuses.

## 4. Notifications
- In-app for customers (bell icon) and for owners and staff.
- Read/unread state, history, and per-user preferences (mute by type).
- Each event has a unique key, so the same event is never announced twice (for example, a low-stock alert at most once per item per day).
- Customer events: missing info, quotation, approval or rejection, invoice/payment pending, payment recorded, production started or finished, artwork issues or review, ready, out for delivery, delivered.
- Owner events: new enquiry, new order awaiting approval, artwork upload, payment recorded, delayed orders, low stock, agent needs help.
- **Email and WhatsApp are not implemented.** They're declared in `services/notify.py` and shown in the app as "not set up yet".

## 5. Production scheduling
- **Machines** (Production → Machines): capacity is the total of active *Printer* machines. If no machines are set up, the shop's daily capacity setting is used.
- Approving an order books **tasks** day by day, each on the printer with the most free time that day.
- **Calendar**: day, week or 2-week view; urgent orders are listed first.
- Plan a task: change its day, stage, machine or employee (Owner and Manager only).
- Start / Done buttons: the first started task moves the order to *In Production*; when every task is done, the order moves to *Quality Check*.
- Conflicts are flagged: an overbooked day, an overbooked machine, a task after the approved date, an employee with more than 8 hours of tasks.
- All dates are shown as estimates. Changing a task never changes the date promised to the customer.

## 6. AI business insights (Analytics page)
- KPIs for any date range: revenue (approved orders, cancelled ones excluded), payments received (minus refunds), outstanding today, new orders, completed orders. Each figure shows how it's defined.
- **Ask** box: the AI (or keyword rules in Demo Mode) only *chooses* one of 10 fixed reports and a period. The numbers come from database queries limited to your shop.
- Questions it can't answer get a list of supported topics instead of a made-up answer.

## 7. Employees and roles
- Roles: Owner, Manager, Order Staff, Production Staff. The full permission table is in `services/permissions.py` and is checked on **every** API call.
- Owners add, edit and deactivate staff. A deactivated account's open session stops working immediately.
- No one can create another owner here, change their own role, or deactivate the owner.
- Activity log per employee (approvals, status changes, payments, stock, tasks, purchases).
- The old "staff" role became Production Staff during migration.

## 8. Suppliers and purchases (Inventory tabs)
- Suppliers with contact details; materials linked to suppliers and unit costs.
- Purchase orders `PO-<shop>-0001` with items, quantities and costs.
- **Received** adds the quantities to stock exactly once; a second "Received" is refused. Pending orders can be cancelled.
- Spend summary for the month and all time, plus total spend per supplier.

## 9. Agent improvements
- **Escalation to the owner** happens when a customer asks for a product the shop doesn't list, asks for a person, gets stuck on the same question 3 times, or when a price is missing in the shop's configuration.
- The order is flagged "needs your help" with the reason, and the owner is notified. The owner replies and resolves it from the order screen.
- A new-enquiry notification is sent on the customer's first message.

## 10. Shop profile
- Photo gallery and portfolio: JPG/PNG, max 12 photos of up to 5 MB each, shown on the public shop page.
- "Use my current location" button and a link to check the pin on OpenStreetMap.

## Migration (v2 → v3)
`python -m app.migrate` (it also runs automatically when the backend starts):
- adds 23 columns and 7 tables: invoices, payment_records, machines, suppliers, purchase_orders, purchase_items, shop_images
- rebuilds the `notifications` table so `order_id` can be empty, copying every existing row
- renames payment statuses (Unpaid → Pending, Advance Paid → Partially Paid) and roles (staff → production)

It's safe to run more than once, and nothing is deleted.

## Not done / limits
- No online payment gateway, email or WhatsApp; these need provider accounts and API keys.
- No employee availability or leave calendar. The conflict check only flags more than 8 hours of tasks per day.
- Price-list upload (CSV/PDF) is not implemented; prices are still edited on the Pricing page.
- The map uses manual coordinates or the browser's location; there's no drag-a-pin map.
- Delayed-order alerts are created when an owner or staff member opens notifications or the dashboard (no background job).
- Insight questions in Demo Mode use keyword matching, so unusual wording may not match a report.
