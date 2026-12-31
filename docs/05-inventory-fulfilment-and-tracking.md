# MediBridge — Inventory Reservation, Fulfilment & Live Tracking Architecture

## 1. Inventory Reservation & Concurrency Strategy

### 1.1 Fundamental Rules
1. **Separate Ledgers**: `hub_inventory` and `partner_inventory` are distinct tables with separate foreign keys and pricing.
2. **Derived Availability**: `available_quantity = total_quantity - reserved_quantity` enforced at database level with `CHECK (reserved_quantity >= 0 AND total_quantity >= 0 AND reserved_quantity <= total_quantity)`.
3. **FEFO Batch Eligibility**: Only batches where `expiry_date > CURRENT_DATE` (plus configurable safety buffer `min_shelf_life_days`, e.g., 7 days) and `is_recalled = FALSE` can be allocated.
4. **Row-Level Pessimistic Locking (`SELECT ... FOR UPDATE`)**:
   - Any reservation request opens a serializable/read-committed transaction in PostgreSQL.
   - Candidate inventory rows for `(medicine_id)` are sorted deterministically (`ORDER BY batch.expiry_date ASC, inventory.id ASC`) before acquiring `SELECT ... FOR UPDATE` locks — preventing deadlocks when two transactions touch overlapping items.
   - If cumulative eligible `available_quantity < requested_qty`, the transaction rolls back cleanly (or flags insufficient stock without partial silent mutation).
   - Every reserve, release, or deduction atomically creates an `inventory_reservations` row and appends an immutable `inventory_movements` entry.

### 1.2 Competing Checkout Concurrency Flow

```text
Customer A & Customer B concurrently request last 1 unit of Amoxicillin 500mg:
  Tx A acquires row lock on hub_inventory(id=X, total=1, reserved=0, avail=1)
  Tx B waits on PostgreSQL row lock on id=X
  Tx A checks (1 - 0 >= 1) -> increments reserved_quantity to 1, creates reservation, commits
  Tx B acquires lock on id=X (now total=1, reserved=1, avail=0)
  Tx B sees available_quantity = 0 < 1 -> raises InsufficientStockError -> Tx B aborts cleanly
```

---

## 2. Multi-Source Fulfilment & Partner Selection Engine

### 2.1 Allocation Decision Pipeline

1. **Pre-condition Guard**:
   - If any `order_item` has `rx_required_snapshot = TRUE`, verify `order.prescription_id` is present and `prescription.status == 'APPROVED'`. Otherwise block allocation (`409 Conflict`).
2. **Hub-First Evaluation**:
   - Inspect eligible `hub_inventory` batches for each `order_item`.
   - Group all items satisfiable from Central Hub into **Package 1 (`source_type = HUB`)** and reserve Hub stock transactionally in the same DB unit of work.
3. **Partner Sourcing for Remainder / Hub Stock-Out**:
   - For any item (or partial/full item quantity) unavailable at the Central Hub, query eligible `partner_inventory` rows where:
     - `partner_pharmacies.verification_status == 'APPROVED'`
     - `partner_pharmacies.operating_status == 'OPEN'`
     - `partner_inventory.is_available == TRUE`
     - `batch.expiry_date > CURRENT_DATE + buffer` and `is_recalled = FALSE`
     - `available_quantity >= needed_qty`
   - Rank candidate partners using deterministic weighted score visible to Admin:
     - Full coverage of remaining items in single partner (reduces split deliveries)
     - Haversine / OSRM distance to customer drop location
     - Partner unit price vs medicine MRP
     - Historical acceptance SLA
   - **Admin Control**: Auto-allocation proposes the optimal split; Admin reviews/confirms (or picks an alternate partner) and dispatches `procurement_requests`.
4. **Two-Phase Partner Reservation**:
   - Dispatching `SENT_TO_PARTNER` **does NOT reserve partner stock**.
   - Only when the Partner taps **Accept & Confirm Quantities/Price** (`POST /partner/requests/{id}/accept`) does the backend lock `partner_inventory` with `SELECT ... FOR UPDATE`, reserve stock, and transition procurement -> `STOCK_RESERVED`.
   - If the Partner taps **Reject** (or request expires), `0` stock is reserved; the fulfilment remains flagged in `STOCK_CHECK` / `NEEDS_INTERVENTION` so Admin can select another partner.
5. **Direct Partner-to-Customer Logistics**:
   - Partner packages receive their own `deliveries` record (`pickup_type = PARTNER`, `pickup_location_id = partner.location_id`, `drop = customer address`).
   - They are **never** routed back through the Central Hub.

---

## 3. Delivery, Open-Source Navigation & Live Tracking Architecture

### 3.1 Mapping & Routing Stack
- **Vector Map**: `@maplibre/maplibre-react-native` v11+ rendering OpenFreeMap styles (`https://tiles.openfreemap.org/styles/dark` for dark theme, `positron`/`liberty` for light theme).
- **Routing Service**: Configurable `OSRM_BASE_URL` (self-hosted Docker `osrm-backend` with OSM extract for production/dev reliability; never hardcoding demo OSRM as an SLA dependency). Backend `/delivery/deliveries/{id}/route` proxies & normalizes GeoJSON polyline + distance + ETA, with a deterministic straight-line + road-factor fallback if offline/unconfigured (marked `route_source: "estimated_fallback"`).
- **Handover Modes**:
  - `DOORSTEP`: Uses `customer_addresses.latitude/longitude` + building/floor instructions.
  - `MEET_AT_LOCATION`: Stores `orders.meet_latitude/longitude` + `meet_landmark` selected on customer map pin and renders exact pin + instructions to Delivery Partner.

### 3.2 Location-History & Battery-Friendly Tracking Strategy
- **Do NOT insert every GPS tick into Neon PostgreSQL** (protects Neon free-tier compute & storage limits).
- **Hot Path**:
  1. Delivery Partner app captures GPS via `expo-location` foreground/background task (`timeInterval: 5000ms`, `distanceInterval: 10m`, Android Foreground Service notification).
  2. Client pushes coordinates over WebSocket (`LOCATION_PING`) or batch REST fallback.
  3. Backend updates in-memory (or Redis) `ActiveDeliveryTrack` store (`lat`, `lng`, `heading`, `speed`, `accuracy`, `recorded_at`) and broadcasts `LOCATION_UPDATED` immediately to authorized `order:{order_id}` and `admin:ops` WebSocket rooms.
  4. Backend updates `deliveries.last_known_latitude/longitude/last_location_at` and inserts into `delivery_locations` **only when** `distance_moved >= 30m` OR `elapsed >= 30s` (or on key lifecycle events).
- **Stale / Permission / Offline Handling**:
  - UI displays `last_known_location` alongside relative freshness (`Updated 12s ago` vs amber `Signal stale · Last seen 4m ago`).
  - Tracking automatically halts and stops `TaskManager` background service as soon as delivery reaches `DELIVERED` or `CANCELLED`.

### 3.3 Backend-Verified OTP Proof of Delivery
1. When delivery transitions to `IN_TRANSIT` / `ARRIVED_AT_CUSTOMER`, backend generates a cryptographically random 6-digit OTP (`secrets.randbelow(1_000_000)`), stores `HMAC-SHA256(secret, otp)` in `proof_of_delivery.otp_hash`, `otp_expires_at = now + 15 minutes`, `max_attempts = 5`.
2. Customer views the OTP inside their Order Tracking screen; Delivery Partner enters OTP (plus optional signature / receiver name) at handover.
3. On mismatch: increments `attempts_used`; at `5` failed attempts, locks verification (`locked_until = now + 10 min`) and requires Admin/Customer OTP regeneration.
4. Only on verified OTP match does backend transition `delivery -> DELIVERED`, `fulfilment -> DELIVERED`, log `POD_VERIFIED` + `DELIVERY_COMPLETED`, accrue partner settlement (if Partner package), and evaluate parent `order -> COMPLETED`.
