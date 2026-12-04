# Demo Guide (about 8 minutes)

**Before you start:** both servers running → Owner dashboard → *Reset demo data*. Open two browser windows side by side: customer portal (`localhost:5173`) and owner dashboard (`localhost:5173/owner`).

## Scene 1 – The problem (30 s)
"Customers send half-complete requests like *'500 visiting cards by tomorrow'*. The owner wastes time asking questions, calculating prices and checking stock. PrintFlow AI does that work, and the owner keeps the final say."

## Scene 2 – Customer places an incomplete order (2 min)
1. Customer portal → enter a name + phone → **Start chatting**.
2. Click **Visiting cards (main demo)**, then press **Send** on each scripted line (or type them yourself):
   - `Hi, I need 500 visiting cards by tomorrow.` → agent extracts product, quantity, deadline and asks for **size** only.
   - `Standard` → `300 GSM` → `Full colour, double sided` (two answers in one message) → `Matte lamination` → `I have my own design file`.
3. Point at the **Live order summary**: ticks fill in as details arrive.
4. The **quotation** appears: itemised, 25% urgent surcharge (deadline < 2 days), 18% GST, estimated date, stock status.
5. Optional: type `Change quantity to 1000` → **Quotation v2** with a bulk discount; v1 is kept.
6. Click **Confirm quotation**.

## Scene 3 – Show the agents worked (1 min)
Owner dashboard → **Agent Activity**. Show the real events: Intake extracted 3 fields → Requirement Agent found 6 missing → Communication asked → Quotation calculated ₹… → Inventory verified → Scheduling evaluated → Order Management prepared for approval.

## Scene 4 – Human-in-the-loop approval (1.5 min)
1. **Pending Approvals** → your order, with a *live re-check* of stock and workload.
2. Optionally change the **owner-approved deadline**, then **Approve**.
3. An order ID like `PF-2026-010012` is generated, production time is booked, stock is deducted (see **Inventory**).
4. Mention: staff login (`staff/staff123`) cannot approve → 403.

## Scene 5 – Production + tracking (1 min)
1. **Production** → *Start production* → *Send to QC* → *Mark ready*.
2. Customer window: the chat shows the owner message and the **Updates** panel shows each status. Or use **Track Order** with the new ID.

## Scene 6 – Edge cases (2 min)
Click **New** in the chat to start fresh orders.

**Brochures – stock shortage:** scenario *Brochures — inventory shortage*. 1000 A4 brochures on 170 GSM need ~1050 sheets but only 300 are in stock. The quote warns the customer; the owner's **Approve** is blocked until they restock (Inventory → +1000 → Apply) or tick "I'll restock first".

**Flyers – deadline conflict:** scenario *Flyers — deadline conflict*. 5000 double-sided flyers need ~10 hours of press time, but the next days are already booked (see the capacity bars). The agent says it can't promise tomorrow and suggests the earliest realistic date. It never fakes a guarantee.

## Scene 7 – Business control (30 s)
**Pricing** → change *Base printing charge* for Visiting Cards to 400 → **Save**. Use the calculator on the right, or start a new chat: the new quote uses the new rate. "The AI never invents prices."

## Likely reviewer questions
- **Where is the AI?** Extraction and question phrasing (Gemini in AI Mode). Business decisions are deterministic tools plus a human.
- **What if the LLM is down?** Automatic fallback to Demo Mode, labelled in the UI and logged.
- **Can it be used by many shops?** Yes, every record has `business_id`; log in as `coastal` to see an empty, separate shop.
- **Is the file print-ready?** The system reports detected issues and what it *cannot* verify; it never claims print-ready.
