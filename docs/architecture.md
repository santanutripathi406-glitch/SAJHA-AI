# SAJHA AI architecture

```text
React role workspaces
   |  /api requests
   v
FastAPI application
   ├── Authentication and role checks
   ├── Buyer requirement workflow
   │      ├── Optional Anthropic requirement extraction
   │      ├── Pydantic validation / deterministic fallback
   │      └── Confirmation and structured requirement record
   ├── Collective matching and capacity engine (Python)
   ├── Proposal participants, approval / rejection and quote adjustment
   ├── Relevant partner sourcing requests
   ├── Pricing calculator (Python)
   ├── Market price records and snapshots (SQLAlchemy)
   ├── Supplier matching and optional LLM explanation
   ├── Market analysis over saved supplier data
   ├── Order status workflow
   └── Notifications
          |
          v
SQLAlchemy database (SQLite local / PostgreSQL-compatible URL)
```

## Main data models

- `User`: login identity and role.
- `Business`: entrepreneur product, capacity, material units, workdays, cost and availability.
- `AccountProfile`: organisation details for buyer, entrepreneur and partner accounts.
- `Requirement`: buyer's original text and confirmed structured requirement.
- `Proposal`: collective match, allocation summary and quotation.
- `Participant`: each entrepreneur's proposed units and decision status.
- `Listing`: partner material or logistics listing.
- `PriceSnapshot`: a record created when a listing is added or updated.
- `Ask`: partner sourcing request linked to a proposal and relevant listing.
- `Event`: proposal status history.
- `Note`: user notification.
- `Order`: confirmed proposal and fulfilment status.

## Main workflow

1. Buyer text is analysed through Anthropic when configured, otherwise a labelled rule-based parser is used.
2. Buyer reviews and confirms the extracted product, quantity, deadline, location and specifications.
3. Capacity calculation compares confirmed product against entrepreneur profiles and calculates feasible units from daily capacity, working days, free capacity and material units.
4. A proposal is created only when the requested total quantity can be allocated. Each entrepreneur is asked to approve their allocation.
5. Relevant partner listings create sourcing requests. Material listings are filtered by product keywords; logistics listings are filtered by delivery location where available.
6. If a maker rejects, the proposal is recalculated excluding that maker. If the remaining capacity is insufficient, the buyer is notified and can submit a revised requirement.
7. When all current participants accept, the buyer may confirm the proposal. A trackable order is created.
8. Entrepreneur, partner and buyer status changes are constrained by role and workflow stage.

## Intelligence design

- LLM: requirement extraction; optional language explanations for supplier matching and market analysis. Model output is treated as untrusted and validated before use.
- Deterministic Python: product normalisation, capacity allocation, feasibility gaps, cost estimates, market price statistics, listing matching and status transitions.
- Source provenance: market and sourcing views identify partner-entered records and do not present them as verified live market feeds.
