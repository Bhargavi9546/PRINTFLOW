# Customer Marketplace (v2)

Customers create an account, discover print shops, and chat with **each shop's own AI order agent**. The owner side is unchanged except for one new page: **Shop Profile**.

## URLs

| URL | What |
|---|---|
| `/` | Marketplace landing page |
| `/register`, `/login` | Customer sign up / log in |
| `/app` | Customer Home |
| `/app/shops`, `/app/shops/:slug` | Explore shops, shop profile |
| `/app/chats`, `/app/chats/:code` | My Chats, a conversation |
| `/app/orders`, `/app/profile` | My Orders, Profile |
| `/guest`, `/shop/:slug` | Old guest ordering (no account), still works |
| `/owner/...` | Owner dashboard (unchanged) + new `/owner/profile` |

## Demo logins (after `python -m app.seed`)

| Who | Login | Password |
|---|---|---|
| Customer | `demo@printflow.test` | `demo1234` |
| Sri Lakshmi Printers owner | `owner` | `owner123` |
| Sri Sai Printers owner | `saiowner` | `owner123` |
| ABC Digital Prints owner | `abcowner` | `owner123` |

ABC Digital Prints' sample prices are 1.5× Sri Sai's, so you can see that each chat uses its own shop's prices. ABC has no phone/hours saved on purpose: its agent says so instead of inventing them. **No reviews or ratings are seeded.**

## Database changes (additive, existing data kept)

New tables:
- `customer_accounts`: marketplace customers (name, email, phone, city, PIN, optional lat/lng, hashed password, `token_version`)
- `conversations`: `code`, `account_id`, `business_id` (**permanent**), `current_order_id`, `last_message`, `last_activity_at`, `last_customer_message_at`. Unique per (customer, shop).
- `reviews`: `account_id`, `business_id`, `order_id` (**unique**: one review per order), `rating` 1–5, `comment`

New columns:
- `businesses`: description, address, city, pincode, phone, email, opening_hours, latitude, longitude, logo_url, listed
- `customers.account_id`: links a shop's own customer record to the marketplace account
- `orders.conversation_id`, `conversation_messages.conversation_id`

Migration: `python -m app.migrate` (also runs automatically at backend start). It only creates new tables and adds missing columns. It never drops anything.

## How customer auth works
- Passwords: PBKDF2-SHA256 with a random salt (same as owners).
- Login returns a signed token with `typ: "customer"`, valid for 14 days, stored in the browser as `pf_customer_token` (owner token is a separate key).
- Owner APIs reject customer tokens (403) and customer APIs reject owner tokens (403).
- **Logout really logs out**: it bumps `token_version`, so every older token stops working. Changing the password does the same.

## How shop-specific conversations work
1. "Chat with Shop Agent" calls `POST /api/customer/conversations {shop_slug}`. The server finds the shop and **gets or creates** the one conversation for (this customer, this shop).
2. `conversations.business_id` can never change. A database-model validator raises an error if code tries.
3. Sending a message only takes `{message}`. The shop is read from the conversation row in the database. Extra fields like `shop_slug` or `business_id` in the request are ignored.
4. Each order inside a conversation belongs to that shop. The existing LangGraph agents run with that shop's products, price rules, stock, capacity and profile. Nothing from another shop is loaded.
5. New agent node **Shop info**: answers address, hours, contact, services and price-list questions only from fields the owner saved; if a field is empty, it says the shop hasn't provided it.
6. After an order is completed or cancelled, the next message starts a new order in the **same** conversation. A **New order** button is also available.
7. Owner approval, production updates and messages flow back into the same conversation.

## APIs added (`/api/customer/...`)

| Method | Path | Auth |
|---|---|---|
| POST | `/auth/register`, `/auth/login` | public |
| POST | `/auth/logout` | customer |
| GET/PUT | `/me` | customer |
| PUT | `/me/password` | customer |
| GET | `/shops?q&service&city&pincode&lat&lng` | public |
| GET | `/shops/{slug}` | public (no price rules exposed) |
| GET | `/home` | customer |
| GET/POST | `/conversations` | customer |
| GET | `/conversations/{code}` | customer, owner of chat only |
| POST | `/conversations/{code}/messages`, `/confirm`, `/new-order`, `/files` | customer, owner of chat only |
| GET | `/orders`, `/orders/{id}` | customer, own orders only |
| POST/PUT | `/orders/{id}/review` | customer, completed own orders only |

Owner API added: `GET/PUT /api/owner/shop-profile`.

## Nearby shops
- With location permission (or a saved location in Profile): sorted by real straight-line distance (km).
- Without it: matched by **same PIN code**, then **same postal region** (first 3 digits), or same city, and **labelled as such**. It is not presented as an exact distance.
- Shops without a saved address are listed but never shown as "nearby".

## Known limitations
- No email verification or "forgot password".
- No saved/favourite shops.
- Shop logos are an image URL the owner pastes (no upload).
- PIN codes are not converted to map coordinates (no geocoding service); PIN matching is by region.
- Reviews are allowed only for completed orders; they can be edited but not deleted.
- In-app notifications only (no SMS/email).
