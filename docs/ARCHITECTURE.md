# PrintFlow AI – Architecture

## Why this is *agentic*, not a chatbot

| Requirement | Where it lives |
|---|---|
| LangGraph orchestration | `backend/app/agents/graph.py` → `build_graph()` |
| Shared state across agents | `OrderState` TypedDict passed between nodes |
| Structured output | Gemini `responseSchema` JSON → validated by `extraction.normalise()` |
| Agents use backend tools | nodes call `pricing`, `inventory`, `scheduling`, `orders` services |
| Conditional routing | `add_conditional_edges("requirements", ...)` → ask / clarify / quote / confirm |
| Detects missing info, asks follow-ups | `requirements_node` + `ask_node` |
| State kept between messages | `orders.pending_field` + `order_specifications.data` in SQLite |
| Deterministic business tools | prices, stock and dates are computed by Python, never by the LLM |
| Human approval checkpoint | `/api/owner/orders/{id}/approve` – only the owner role can move an order to production |
| Real activity log | every node writes an `agent_events` row; the dashboard reads those rows |

## Workflow (one customer message = one graph run)

```mermaid
flowchart TD
    A[Order Intake Agent<br/>extract fields] --> B[Requirement Collection Agent<br/>merge, find missing / conflicts]
    B -- conflict --> C[Communication: clarify] --> Z((END))
    B -- missing --> D[Communication: ask next question] --> Z
    B -- "confirm" --> E[Order Mgmt: customer confirm] --> Z
    B -- complete --> F[Quotation Agent<br/>pricing engine] --> G[Inventory Agent] --> H[Scheduling Agent] --> I[Order Management Agent] --> J[Communication: present quote] --> Z
    E -.-> K[[Owner approval – human]]
    K --> L[Order ID, stock deducted, slots booked]
```

## The 7 agents

1. **Order Intake** – AI Mode: Gemini returns JSON. Demo Mode: regex rules. Both pass through `normalise()`, which drops any value that isn't an allowed product option, so nothing is invented.
2. **Requirement Collection** – merges new fields, detects contradictions (e.g. "single and double sided", unknown GSM, past date), lists missing required fields per product (`products.required_fields`).
3. **Quotation** – `services/pricing.py`. Itemised: printing, material, finishing, design, bulk discount, urgent surcharge, tax. Each change creates a new `quotation_versions` row; old versions are kept.
4. **Inventory** – estimates sheets (units per sheet + 5% wastage), ink (ml) and lamination, compares with stock, reports shortages and low-stock alerts.
5. **Production Scheduling** – books minutes against daily capacity, skipping non-working days and existing booked orders; adds restock lead time if materials are short. Tracks *requested*, *estimated* and *owner-approved* dates separately.
6. **Order Management** – status machine with allowed transitions, order IDs, duplicate detection, status history, audit log.
7. **Customer Communication** – chat replies and in-app notifications (identical repeats are skipped).

## Safety rules enforced in code

- The LLM output is never written to the DB directly; only validated fields go through `requirements_node`.
- Prices come only from `pricing_rules`. The LLM is never asked for a price.
- Approval endpoints require the `owner` role. Staff get HTTP 403.
- Approval is refused (HTTP 409) when stock is short, unless the owner explicitly acknowledges it.
- Every owner query filters by the token's `business_id` (multi-tenant isolation).
- Status changes must follow `TRANSITIONS` in `services/orders.py`.
- Customer endpoints need a random per-enquiry token; public tracking shows no contact details or prices.
- Uploads: extension + magic-byte check, size limit, random stored filename.

## Database (SQLite + SQLAlchemy)

`businesses, users, customers, products, pricing_rules, orders, order_specifications, quotations, quotation_versions, inventory, production_slots, uploaded_files, payments, order_status_history, approval_records, audit_log, conversation_messages, agent_events, notifications`

Every business table has a `business_id` column.
