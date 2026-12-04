# QR Code Ordering (v4)

## How it works
- Every shop has a permanent public link: `<PUBLIC_BASE_URL>/shop/<slug>`. Its QR code contains that link plus `?src=qr`.
  - The `?src=qr` part only labels the visit; it does not decide which shop opens.
  - The QR is made fresh from the link each time, so it is identical every time and changes only when the owner changes the link.
- **Owner → My QR Code** (Owner role only), where the owner can:
  - view the code, copy the link and preview the customer page
  - download: a 2000 px PNG, a branded card PNG (300 DPI), and an A4 PDF poster with the QR drawn as sharp shapes
  - see counts: page opens from the QR, requests from the QR, and approved orders from the QR
  - **Change link**: choose whether old printed QR codes keep working (they forward to the new link) or stop working; old links can be switched on or off later
- **Public page** `/shop/<slug>` (mobile-first), with three tabs:
  - **Request a quote**: a form whose questions depend on the product, with "Not sure" options and help text
  - **Chat with us**
  - **Track order**
  - It shows only public profile fields, never prices, stock, staff or owner details.

## Order flow
1. The form sends a request to `POST /api/public/shops/<slug>/requests`. The server checks:
   - the shop exists, including old links that are still switched on
   - the product belongs to **this** shop
   - every chosen option is one this shop offers
   - the date is in the future, and a delivery address is given when delivery is chosen
2. An order is created in the **existing** Orders table: `channel = qr` or `web_form`, plus email, delivery address and notes.
3. The **existing LangGraph agents** run on the checked form data:
   - details left empty or "Not sure" → the AI asks about them in the chat
   - complete → quote from this shop's price rules, then stock and schedule checks
   - missing price rule → no price is shown, the order is flagged "needs your help", and the owner is notified
4. Every price is labelled an **estimate** until the owner approves.
5. The customer confirms; the order goes to the existing Approvals, Production, Invoices and Notifications. The approval screen starts with the customer's pickup/delivery choice selected.

## Secure guest access
- After sending a request, the customer gets a **private link**: `/shop/<slug>/r/<ref>?t=<random 32-character token>`.
- Track order needs the order ID **plus the same mobile number** (any format). An order ID alone shows nothing.
- After 5 wrong attempts from one network address for one order, tracking is blocked for 15 minutes.
- Uploads go through the existing artwork checks: PDF/JPG/PNG only, the file's content must match its extension, max 15 MB, and the private token is required.

## Database (safe migration, nothing deleted)
- New columns: `businesses.qr_scan_count`, `customers.email`, `orders.channel`, `orders.delivery_address`, `orders.customer_notes`
- New table: `shop_slug_aliases` (old links, each on or off)
- Run `python -m app.migrate` (it also runs automatically when the backend starts)

## Before printing real QR codes
Set `PUBLIC_BASE_URL` in `backend\.env` to your real website address (for example `https://printflow.in`), restart the backend, and download the QR again.

A QR made for `localhost` only works on your own computer. The My QR Code page warns you about this.

## Limits
- QR scans are counted as page opens marked `?src=qr`, once per browser visit. They are not exact camera-scan counts.
- The branded card shows the shop's first letter, not its logo image, because downloading external logo links is not supported.
- The tracking lock is kept in server memory, so it resets when the server restarts. One server only.
- No SMS or OTP check of the mobile number; tracking matches the number the customer typed on the order.
