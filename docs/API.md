# PrintFlow AI – API reference

Interactive docs: **http://127.0.0.1:8000/docs** while the backend runs.

Owner/staff endpoints need `Authorization: Bearer <token>` from `POST /api/auth/login` and are checked against the role permissions in `app/services/permissions.py`. Customer endpoints need a customer token from `POST /api/customer/auth/login`.

## System

| Method | Path | Purpose |
|---|---|---|
| GET | `/api/health` | Health |

## Customer

| Method | Path | Purpose |
|---|---|---|
| GET | `/api/public/mode` | Mode |
| GET | `/api/public/business/{slug}` | Business Info |
| POST | `/api/public/enquiries` | Start |
| GET | `/api/public/enquiries/{ref}` | Get Enquiry |
| POST | `/api/public/enquiries/{ref}/messages` | Send Message |
| POST | `/api/public/enquiries/{ref}/confirm` | Confirm |
| POST | `/api/public/enquiries/{ref}/files` | Upload |
| GET | `/api/public/track/{code}` | Track |
| GET | `/api/public/shop-images/{iid}` | Get Image |

## Owner

| Method | Path | Purpose |
|---|---|---|
| POST | `/api/auth/login` | Login |
| POST | `/api/auth/register` | Register |
| GET | `/api/auth/me` | Me |
| GET | `/api/owner/overview` | Overview |
| GET | `/api/owner/analytics` | Analytics |
| GET | `/api/owner/orders` | List Orders |
| GET | `/api/owner/orders/{order_id}` | Order Detail |
| GET | `/api/owner/approvals` | Approvals |
| POST | `/api/owner/orders/{order_id}/approve` | Approve |
| POST | `/api/owner/orders/{order_id}/reject` | Reject |
| POST | `/api/owner/orders/{order_id}/request-changes` | Request Changes |
| POST | `/api/owner/orders/{order_id}/adjust-quote` | Adjust Quote |
| POST | `/api/owner/orders/{order_id}/status` | Update Status |
| GET | `/api/owner/production` | Production |
| GET | `/api/owner/inventory` | List Inventory |
| POST | `/api/owner/inventory` | Add Inventory |
| PATCH | `/api/owner/inventory/{item_id}` | Update Stock |
| GET | `/api/owner/pricing` | Get Pricing |
| PUT | `/api/owner/pricing` | Save Pricing |
| POST | `/api/owner/pricing/products` | Add Product |
| POST | `/api/owner/pricing/products/{product_id}/rules` | Add Rule |
| POST | `/api/owner/pricing/preview` | Preview Quote |
| GET | `/api/owner/customers` | Customers |
| GET | `/api/owner/payments` | Payments |
| POST | `/api/owner/orders/{order_id}/payments` | Record Payment |
| GET | `/api/owner/orders/{order_id}/billing` | Billing |
| PUT | `/api/owner/orders/{order_id}/invoice` | Edit Invoice |
| GET | `/api/owner/orders/{order_id}/invoice.pdf` | Invoice Pdf |
| GET | `/api/owner/activity` | Activity |
| GET | `/api/owner/notifications` | Notifications |
| POST | `/api/owner/notifications/read` | Mark Read |
| GET | `/api/owner/notification-preferences` | Get Prefs |
| PUT | `/api/owner/notification-preferences` | Set Prefs |
| GET | `/api/owner/shop-profile` | Get Shop Profile |
| PUT | `/api/owner/shop-profile` | Save Shop Profile |
| GET | `/api/owner/workflow-graph` | Workflow Graph |
| POST | `/api/owner/demo/reset` | Reset Demo |

## Customer marketplace

| Method | Path | Purpose |
|---|---|---|
| POST | `/api/customer/auth/register` | Register |
| POST | `/api/customer/auth/login` | Login |
| POST | `/api/customer/auth/logout` | Logout |
| GET | `/api/customer/me` | Me |
| PUT | `/api/customer/me` | Update Me |
| PUT | `/api/customer/me/password` | Change Password |
| GET | `/api/customer/shops` | Shops |
| GET | `/api/customer/shops/{slug}` | Shop Profile |
| GET | `/api/customer/home` | Home |
| GET | `/api/customer/conversations` | List Conversations |
| POST | `/api/customer/conversations` | Start Conversation |
| GET | `/api/customer/conversations/{code}` | Get Conversation |
| POST | `/api/customer/conversations/{code}/messages` | Send Message |
| POST | `/api/customer/conversations/{code}/new-order` | New Order |
| POST | `/api/customer/conversations/{code}/confirm` | Confirm |
| POST | `/api/customer/conversations/{code}/files` | Upload |
| GET | `/api/customer/orders` | My Orders |
| GET | `/api/customer/orders/{order_id}` | Order Detail |
| GET | `/api/customer/orders/{order_id}/invoice.pdf` | My Invoice Pdf |
| GET | `/api/customer/notifications` | My Notifications |
| POST | `/api/customer/notifications/read` | Read Notifications |
| GET | `/api/customer/notification-preferences` | My Prefs |
| PUT | `/api/customer/notification-preferences` | Set My Prefs |
| POST | `/api/customer/orders/{order_id}/review` | Review |
| PUT | `/api/customer/orders/{order_id}/review` | Edit Review |

## Operations

| Method | Path | Purpose |
|---|---|---|
| GET | `/api/owner/employees` | Employees |
| POST | `/api/owner/employees` | Add Employee |
| PATCH | `/api/owner/employees/{emp_id}` | Update Employee |
| GET | `/api/owner/activity-log` | Activity Log |
| GET | `/api/owner/machines` | Machines |
| POST | `/api/owner/machines` | Add Machine |
| PUT | `/api/owner/machines/{mid}` | Edit Machine |
| GET | `/api/owner/production/calendar` | Calendar |
| PATCH | `/api/owner/production/tasks/{task_id}` | Update Task |
| POST | `/api/owner/production/tasks` | Add Task |
| POST | `/api/owner/orders/{order_id}/priority` | Set Priority |
| POST | `/api/owner/orders/{order_id}/resolve-attention` | Resolve Attention |
| POST | `/api/owner/orders/{order_id}/artwork/{file_id}/review` | Review Artwork |
| GET | `/api/owner/files/{file_id}` | Download File |
| GET | `/api/owner/suppliers` | Suppliers |
| POST | `/api/owner/suppliers` | Add Supplier |
| PUT | `/api/owner/suppliers/{sid}` | Edit Supplier |
| PUT | `/api/owner/inventory/{item_id}/supplier` | Link Supplier |
| GET | `/api/owner/purchases` | Purchases |
| POST | `/api/owner/purchases` | Create Purchase |
| POST | `/api/owner/purchases/{pid}/receive` | Receive Purchase |
| POST | `/api/owner/purchases/{pid}/cancel` | Cancel Purchase |
| GET | `/api/owner/insights/summary` | Insights Summary |
| POST | `/api/owner/insights/ask` | Insights Ask |
| GET | `/api/owner/shop-images` | List Images |
| POST | `/api/owner/shop-images` | Upload Image |
| DELETE | `/api/owner/shop-images/{iid}` | Delete Image |
