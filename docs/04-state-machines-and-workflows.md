# MediBridge — State Machines & Clinical Workflows

Every status transition is enforced inside backend service methods using an explicit transition table. Invalid transitions raise `InvalidStateTransitionError` (`409 Conflict`) and are logged without mutating data.

---

## 1. Parent Order State Machine

```mermaid
stateDiagram-v2
    [*] --> PENDING_REVIEW: Checkout created
    PENDING_REVIEW --> AWAITING_PHARMACIST: Prescription attached / needs review
    PENDING_REVIEW --> APPROVED: OTC-only order verified
    AWAITING_PHARMACIST --> APPROVED: Pharmacist approves Rx
    AWAITING_PHARMACIST --> REJECTED: Pharmacist rejects Rx
    AWAITING_PHARMACIST --> CANCELLED: Customer cancels before allocation
    APPROVED --> PROCESSING: Allocation & package creation started
    PROCESSING --> PARTIALLY_FULFILLED: At least one package delivered / active split
    PROCESSING --> OUT_FOR_DELIVERY: All active packages picked up / in transit
    PARTIALLY_FULFILLED --> OUT_FOR_DELIVERY: Remaining packages in transit
    PARTIALLY_FULFILLED --> COMPLETED: All packages delivered/resolved
    OUT_FOR_DELIVERY --> COMPLETED: All packages DELIVERED
    PENDING_REVIEW --> CANCELLED
    APPROVED --> CANCELLED
    PROCESSING --> CANCELLED: Admin cancels before pickup
    CANCELLED --> REFUND_PENDING: Pre-paid order
    REJECTED --> REFUND_PENDING: Pre-paid order
    REFUND_PENDING --> REFUNDED: Refund settled
```

**Parent Completion Invariant**: `orders.status` transitions to `COMPLETED` **only** when every non-cancelled `fulfilment` belonging to that `order_id` is in `DELIVERED` (or resolved via approved cancellation/return workflow) and at least one package was `DELIVERED`.

---

## 2. Prescription State Machine

```mermaid
stateDiagram-v2
    [*] --> UPLOADED: Private upload stored
    UPLOADED --> PROCESSING: Extraction job started
    PROCESSING --> EXTRACTED: Valid Pydantic JSON parsed
    PROCESSING --> FAILED: Unreadable / corrupt file
    EXTRACTED --> NEEDS_REVIEW: Catalogue matching done
    NEEDS_REVIEW --> APPROVED: Pharmacist confirms
    NEEDS_REVIEW --> REJECTED: Pharmacist rejects
    NEEDS_REVIEW --> CLARIFICATION_REQUIRED: Pharmacist requests clearer photo/info
    CLARIFICATION_REQUIRED --> UPLOADED: Customer uploads replacement Rx
    FAILED --> UPLOADED: Customer uploads replacement Rx
```

---

## 3. Fulfilment Package State Machine

```mermaid
stateDiagram-v2
    [*] --> CREATED
    CREATED --> STOCK_CHECK
    STOCK_CHECK --> STOCK_RESERVED: Hub FEFO lock succeeded
    STOCK_CHECK --> AWAITING_PARTNER_CONFIRMATION: Sent to Partner Pharmacy
    STOCK_CHECK --> FAILED: Insufficient eligible stock
    AWAITING_PARTNER_CONFIRMATION --> STOCK_RESERVED: Partner accepts & locks stock
    AWAITING_PARTNER_CONFIRMATION --> STOCK_CHECK: Partner rejects / expires -> Admin picks another partner
    STOCK_RESERVED --> PREPARING
    PREPARING --> READY_FOR_PICKUP
    READY_FOR_PICKUP --> PICKED_UP: Delivery Partner assigned & pickup confirmed
    PICKED_UP --> OUT_FOR_DELIVERY
    OUT_FOR_DELIVERY --> DELIVERED: Backend OTP POD verified
    OUT_FOR_DELIVERY --> FAILED: Undeliverable after attempts
    FAILED --> RETURNED: Stock returned to source
    CREATED --> CANCELLED
    STOCK_CHECK --> CANCELLED
    AWAITING_PARTNER_CONFIRMATION --> CANCELLED
    STOCK_RESERVED --> CANCELLED: Releases active reservation
```

---

## 4. Procurement Request State Machine

```mermaid
stateDiagram-v2
    [*] --> CREATED
    CREATED --> SENT_TO_PARTNER
    SENT_TO_PARTNER --> ACCEPTED: Partner confirms qty & price -> stock reserved
    SENT_TO_PARTNER --> REJECTED: Partner declines -> 0 stock reserved
    SENT_TO_PARTNER --> EXPIRED: SLA timeout -> 0 stock reserved
    ACCEPTED --> STOCK_RESERVED
    STOCK_RESERVED --> READY_FOR_PICKUP
    READY_FOR_PICKUP --> PICKED_UP: Requires active delivery assignment
    PICKED_UP --> COMPLETED: Delivery completed & settlement accrued
    CREATED --> CANCELLED
    SENT_TO_PARTNER --> CANCELLED
    ACCEPTED --> CANCELLED: Releases partner reservation
```

---

## 5. Delivery State Machine

```mermaid
stateDiagram-v2
    [*] --> ASSIGNED: Admin assigns delivery partner
    ASSIGNED --> ACCEPTED: Partner accepts assignment
    ASSIGNED --> ASSIGNED: Partner rejects -> reassigned to new partner
    ACCEPTED --> ARRIVED_AT_PICKUP
    ARRIVED_AT_PICKUP --> PICKED_UP: Package verified + Partner handover confirmed
    PICKED_UP --> IN_TRANSIT
    IN_TRANSIT --> ARRIVED_AT_CUSTOMER
    ARRIVED_AT_CUSTOMER --> AWAITING_POD: OTP issued / validated screen open
    AWAITING_POD --> DELIVERED: Backend OTP verified
    IN_TRANSIT --> FAILED: Delivery exception
    AWAITING_POD --> FAILED: Max POD failures / unreachable
    ASSIGNED --> CANCELLED
    ACCEPTED --> CANCELLED
```

---

## 6. AI Prescription Processing Workflow

```mermaid
sequenceDiagram
    participant C as Customer App
    participant API as FastAPI Prescriptions
    participant Store as Private File Storage
    participant AI as Gemini API / Tesseract
    participant DB as Neon PostgreSQL
    participant Ph as Pharmacist App

    C->>API: POST /prescriptions/upload (Image or PDF)
    API->>API: Validate MIME, magic bytes, max size (10MB), SHA-256
    API->>Store: Save privately (non-public path)
    API->>DB: Insert Prescription (UPLOADED -> PROCESSING)
    API->>AI: Multimodal extract with Pydantic response_schema (nullable fields)
    alt Gemini quota / error
        API->>AI: Fallback to Tesseract OCR + structured parser
    end
    API->>API: Pydantic validation (no invented strengths/dosages/qty)
    API->>DB: Fuzzy/ingredient match against medicines table
    API->>DB: Store Extraction + Items + Warnings, status = NEEDS_REVIEW
    API-->>Ph: WebSocket admin:ops PRESCRIPTION_EXTRACTED
    Ph->>API: GET /prescriptions/{id} + GET /prescriptions/{id}/file
    Ph->>API: POST /admin/prescriptions/{id}/review (APPROVED / REJECTED / CLARIFICATION_REQUIRED + corrections)
    API->>DB: Append prescription_reviews + audit_logs + update linked order
    API-->>C: Notify customer (WebSocket + Notification inbox)
```

### Anti-Hallucination & Clinical Guardrails
- Gemini prompt explicitly instructs: *"Extract only text legibly present in the prescription image/PDF. Set any illegible, absent, or uncertain field to `null`. Never infer or fabricate medicine names, strengths, dosages, frequencies, durations, quantities, or prescriber details. Add human-readable warnings for smudged handwriting, cropped regions, or ambiguous units."*
- Output parsed through strict Pydantic schema (`PrescriptionExtractionOutput`) where every medicine attribute except `raw_line` is `Optional[...]`.
- Confidence score (`0.0–1.0`) is displayed to the pharmacist as a visual triage aid only — never used for auto-approval.
