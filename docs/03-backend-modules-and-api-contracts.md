# MediBridge — Backend Module Responsibilities & API Contracts

## 1. Modular Monolith Directory Structure

```text
backend/
├── alembic/
│   ├── env.py
│   └── versions/
├── app/
│   ├── main.py                  # FastAPI lifespan, CORS, exception handlers, router mount
│   ├── core/
│   │   ├── config.py            # Pydantic Settings (env vars, secrets, limits)
│   │   ├── database.py          # Async SQLAlchemy engine, session factory, Neon SSL config
│   │   ├── security.py          # Argon2 hashing, JWT access/refresh tokens, OTP HMAC
│   │   ├── permissions.py       # Role enum, get_current_user, require_roles(...)
│   │   ├── rate_limit.py        # Sliding-window rate limiter (login, OTP, upload)
│   │   ├── storage.py           # Private file storage abstraction (local / S3-compatible)
│   │   ├── ws_manager.py        # Authenticated WebSocket room registry & dispatcher
│   │   ├── audit.py             # Immutable audit log writer
│   │   └── exceptions.py        # Typed domain errors -> RFC-7807 / structured JSON responses
│   └── modules/
│       ├── auth/                # router.py, schemas.py, service.py, repository.py, models.py
│       ├── customers/           # customer profiles, addresses
│       ├── medicines/           # categories, medicines, ingredients, images, search
│       ├── prescriptions/       # upload, Gemini/Tesseract extraction, matching, pharmacist review
│       ├── inventory/           # hub & partner stock, batches, FEFO reservations, movements
│       ├── orders/              # cart, checkout, order lifecycle, cancellations, reports
│       ├── fulfilment/          # allocation engine, mixed-source splitting, package orchestration
│       ├── partners/            # pharmacy onboarding, verification, profile, settlements
│       ├── procurement/         # sourcing requests, partner confirmation, handover readiness
│       ├── deliveries/          # assignments, OSRM routing, tracking, OTP POD
│       ├── payments/            # COD, simulated payments, webhooks, refunds
│       └── notifications/       # in-app feed, unread counts, push token hooks
└── tests/
    ├── unit/
    ├── integration/
    └── concurrency/
```

---

## 2. Module Responsibilities

| Module | Primary Responsibility | Strict Boundaries |
|---|---|---|
| `auth` | Registration (Customer, Partner Pharmacy applicant, Delivery Partner applicant), Argon2id password verify, JWT access + rotating refresh tokens, password reset, session revocation, RBAC role resolution. | Never allows self-signup as `ADMIN_PHARMACIST`. Enforces rate limits on login & reset. |
| `customers` | Customer profile CRUD, multi-address management (atomic single default address toggle), order history views. | Customers can read/mutate only their own profile & addresses. |
| `medicines` | Catalogue CRUD (Admin/Pharmacist), ingredient/image management, fuzzy & generic/brand/strength/dosage-form search, suggestion autocomplete, stock availability projection. | Excludes expired batches from customer-facing availability counts. |
| `prescriptions` | Private file validation & storage, Gemini structured extraction + Tesseract fallback, catalogue matching, Pharmacist side-by-side review, clarification replacement. | AI never approves prescriptions or invents fields. Files served only via authorized endpoints. |
| `inventory` | Hub and Partner inventory management, batches & expiry tracking, atomic `SELECT ... FOR UPDATE` FEFO reservations, immutable `inventory_movements`, low-stock & expiry alerts. | Hub and Partner inventory tables remain separate; `available_quantity` never drops below `0`. |
| `orders` | Cart CRUD, checkout validation, order creation, parent status aggregation (`COMPLETED` only when all packages resolved), cancellation & refund initiation. | Rejects silent substitution or item removal; checks prescription requirement strictly. |
| `fulfilment` | Core multi-source allocation engine: checks Hub stock, selects eligible verified Partners (location, operating status, price, stock), creates Hub/Partner packages, coordinates two-phase partner confirmation. | Only transitions parent order and creates pickup assignments via enforced state machine. |
| `partners` | Partner onboarding & license verification (Admin approval/suspension), partner dashboard stats, partner inventory & pricing CRUD, settlement ledger. | Unverified or suspended partners cannot receive sourcing requests or sell stock. |
| `procurement` | Dispatches `SENT_TO_PARTNER` requests, enforces partner acceptance/rejection & quantity/price confirmation, triggers partner stock reservation on acceptance, tracks `READY_FOR_PICKUP` and physical handover only after authorized delivery assignment exists. | Rejection leaves zero reserved stock and flags Admin/Fulfilment for partner re-selection. |
| `deliveries` | Admin delivery partner assignment, partner accept/reject, Hub & Partner direct-to-customer pickup, OSRM route fetch, live WebSocket + throttled GPS tracking, Doorstep & Meet-at-location coordinates, backend-generated & verified OTP POD. | Never marks `DELIVERED` without valid OTP verification; enforces expiry & attempt limits. |
| `payments` | COD collection recording, simulated payment flows, gateway webhook signature verification, idempotent transaction logging, refund & partner settlement record creation. | Duplicate webhooks with identical `external_event_id` or `idempotency_key` are safe no-ops. |
| `notifications` | Persisted in-app notification inbox, real-time WebSocket push, optional Expo push token registration. | Scoped strictly to `user_id`. |

---

## 3. REST API Contracts (`/api/v1`)

### 3.1 Auth & Users (`/api/v1/auth`, `/api/v1/customers`)
- `POST /auth/register` — Register Customer, Partner applicant, or Delivery applicant (`201 Created`).
- `POST /auth/login` — Email/phone + password -> `access_token`, `refresh_token`, `user` + `roles` (Rate-limited).
- `POST /auth/refresh` — Rotate refresh token (`401` on reuse/revocation).
- `POST /auth/logout` — Revoke active refresh session.
- `POST /auth/forgot-password` & `POST /auth/reset-password` — Reset token request & verification (Rate-limited).
- `GET /auth/me` — Current user identity, active roles, role profile status.
- `GET/PATCH /customers/me/profile` — Customer profile details & theme preference.
- `GET/POST /customers/me/addresses`, `PATCH/DELETE /customers/me/addresses/{address_id}`, `POST /customers/me/addresses/{address_id}/default` — Customer multi-address book.

### 3.2 Medicines & Catalogue (`/api/v1/medicines`, `/api/v1/categories`)
- `GET /categories` — Active medicine categories.
- `POST/PATCH /admin/categories` — Admin category CRUD.
- `GET /medicines` — Query params: `q`, `category_id`, `dosage_form`, `strength`, `rx_required`, `in_stock_only`, `page`, `limit`.
- `GET /medicines/suggestions?q=...` — Typeahead brand/generic/ingredient matches.
- `GET /medicines/{medicine_id}` — Detailed medicine info, ingredients, images, stock badge, Rx badge.
- `POST/PATCH /admin/medicines` — Admin/Pharmacist medicine, ingredient & image management.

### 3.3 Prescriptions (`/api/v1/prescriptions`)
- `POST /prescriptions/upload` (`CUSTOMER`) — Multipart upload (JPEG/PNG/WEBP/PDF, max 10 MB), stores privately, dispatches extraction.
- `POST /prescriptions/{id}/replace` (`CUSTOMER`) — Replaces `CLARIFICATION_REQUIRED` or `FAILED` prescription, preserving audit chain.
- `GET /prescriptions/mine` (`CUSTOMER`), `GET /prescriptions/{id}` (`CUSTOMER` owner or `ADMIN_PHARMACIST`).
- `GET /prescriptions/{id}/file` (`CUSTOMER` owner or `ADMIN_PHARMACIST`) — Authorized streaming download of private file.
- `GET /admin/prescriptions/queue` (`ADMIN_PHARMACIST`) — Queue filtered by status (`NEEDS_REVIEW`, `CLARIFICATION_REQUIRED`, etc.).
- `POST /admin/prescriptions/{id}/review` (`ADMIN_PHARMACIST`) — Body: `{ decision, remarks, item_corrections[] }` -> records review + updates order status if linked.

### 3.4 Inventory (`/api/v1/admin/inventory`, `/api/v1/partner/inventory`)
- `GET /admin/inventory/hub` — Hub stock by medicine & batch with `total_quantity`, `reserved_quantity`, `available_quantity`, `expiry_date`, low-stock & expiring filters.
- `POST /admin/inventory/hub/stock-in` — Add batch & quantity, writes `STOCK_IN` movement.
- `POST /admin/inventory/hub/adjust` — Stock correction / expiry write-off with mandatory reason & audit entry.
- `GET /admin/inventory/movements` — Ledger query by medicine/location/reference.
- `GET /admin/inventory/alerts` — Low-stock + expiring-within-N-days batches.
- `GET /partner/inventory`, `POST /partner/inventory`, `PATCH /partner/inventory/{id}` (`PARTNER_PHARMACY`, verified partner only) — Manage partner stock, batches, price, availability.

### 3.5 Cart, Orders & Fulfilment (`/api/v1/cart`, `/api/v1/orders`, `/api/v1/admin/orders`)
- `GET /cart`, `POST /cart/items`, `PATCH /cart/items/{item_id}`, `DELETE /cart/items/{item_id}`.
- `POST /orders/checkout` (`CUSTOMER`) — Body: `{ address_id, handover_mode, meet_latitude?, meet_longitude?, meet_landmark?, prescription_id?, payment_method }`.
- `GET /orders` (`CUSTOMER`) — Customer order history + summary statuses.
- `GET /orders/{order_id}` (`CUSTOMER` owner or `ADMIN_PHARMACIST`) — Full order, packages, fulfilment sources, tracking & payment info.
- `POST /orders/{order_id}/cancel` (`CUSTOMER` before dispatch or `ADMIN_PHARMACIST`) — Releases active reservations and creates refund if paid.
- `GET /admin/orders` (`ADMIN_PHARMACIST`) — Filterable operational queue.
- `POST /admin/orders/{order_id}/allocate` (`ADMIN_PHARMACIST`) — Runs/commits allocation plan (Hub + selected Partner candidates) -> generates `fulfilments` + `procurement_requests`.
- `POST /admin/fulfilments/{fulfilment_id}/reassign-partner` (`ADMIN_PHARMACIST`) — Select alternate partner if previous rejected/expired.

### 3.6 Partner Operations & Procurement (`/api/v1/partner/...`)
- `GET /partner/dashboard` — Counts of incoming, accepted, preparing, completed handovers + inventory summary.
- `GET /partner/requests` — Procurement requests addressed to authenticated partner.
- `POST /partner/requests/{request_id}/accept` — Confirm quantities/prices & atomically reserve partner stock (`SELECT ... FOR UPDATE`).
- `POST /partner/requests/{request_id}/reject` — Reject with reason; zero reservation; notifies Admin/Fulfilment.
- `POST /partner/requests/{request_id}/preparing` — Mark package preparing.
- `POST /partner/requests/{request_id}/ready-for-pickup` — Mark package ready.
- `POST /partner/requests/{request_id}/handover` — Confirm physical handover **only if** an accepted `delivery_assignment` exists on the package's `delivery`.
- `GET/PATCH /admin/partners`, `POST /admin/partners/{id}/verify`, `POST /admin/partners/{id}/suspend`.

### 3.7 Deliveries, Navigation & POD (`/api/v1/admin/deliveries`, `/api/v1/delivery/...`)
- `POST /admin/deliveries/{fulfilment_id}/assign` (`ADMIN_PHARMACIST`) — Assign verified online delivery partner (blocks handover without assignment).
- `GET /delivery/dashboard` (`DELIVERY_PARTNER`) — Availability toggle, current assignment, history & earnings summary.
- `PATCH /delivery/availability` (`DELIVERY_PARTNER`) — `ONLINE` / `OFFLINE`.
- `POST /delivery/assignments/{id}/accept` & `/reject`.
- `GET /delivery/deliveries/{id}/route` — Calls OSRM routing service (or fallback) returning GeoJSON route, distance (m), duration (s).
- `POST /delivery/deliveries/{id}/arrived-pickup`, `/confirm-pickup`, `/start-transit`, `/arrived-customer`.
- `POST /delivery/deliveries/{id}/location` — REST fallback for GPS ping when WS temporarily disconnected.
- `POST /delivery/deliveries/{id}/verify-pod` — Body: `{ otp, receiver_name?, signature_base64? }` -> verifies backend OTP hash, expiry, attempt limit; completes delivery & rolls up parent order completion check.
- `GET /orders/{order_id}/packages/{fulfilment_id}/pod-otp` (`CUSTOMER` owner) — Displays customer's active OTP code once delivery is `OUT_FOR_DELIVERY` / `ARRIVED_AT_CUSTOMER`.

### 3.8 Payments, Reports & Notifications
- `POST /payments/orders/{order_id}/initiate`, `POST /payments/orders/{order_id}/simulate-success` (dev/test), `POST /payments/webhooks/{provider}` (HMAC signature + idempotency).
- `GET /admin/reports/summary` (`ADMIN_PHARMACIST`) — Orders, revenue, top medicines, expiring stock, partner sourcing, delivery SLA, cancellations.
- `GET /notifications`, `POST /notifications/{id}/read`, `POST /notifications/read-all`.

---

## 4. WebSocket Contracts (`/api/v1/ws`)

All WebSocket connections pass JWT via `Authorization: Bearer <token>` header (or subprotocol/query token handshake validated before `websocket.accept()`).

| Room Pattern | Authorized Subscribers | Emitted / Accepted Events |
|---|---|---|
| `order:{order_id}` | Owning Customer, `ADMIN_PHARMACIST` | `DELIVERY_ASSIGNED`, `PICKUP_CONFIRMED`, `DELIVERY_STARTED`, `LOCATION_UPDATED`, `ARRIVED_AT_CUSTOMER`, `POD_VERIFIED`, `DELIVERY_COMPLETED`, `ORDER_STATUS_CHANGED` |
| `partner:{partner_pharmacy_id}` | Owning `PARTNER_PHARMACY`, `ADMIN_PHARMACIST` | `PARTNER_REQUEST_CREATED`, `PARTNER_REQUEST_EXPIRED`, `DELIVERY_ASSIGNED` |
| `delivery:{delivery_partner_id}` | Assigned `DELIVERY_PARTNER`, `ADMIN_PHARMACIST` | Inbound: `LOCATION_PING`; Outbound: `DELIVERY_ASSIGNED`, `DELIVERY_CANCELLED` |
| `admin:ops` | `ADMIN_PHARMACIST` only | `PRESCRIPTION_EXTRACTED`, `PARTNER_REQUEST_ACCEPTED`, `PARTNER_REQUEST_REJECTED`, `LOW_STOCK_ALERT`, `ORDER_NEEDS_INTERVENTION`, `DELIVERY_COMPLETED` |
