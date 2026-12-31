# MediBridge — Database Entity Relationship Diagram & Schema

## 1. Design Principles

- **Database Engine**: Neon PostgreSQL (PostgreSQL 16+ compatible).
- **Identifiers**: `UUID` primary keys (`uuid.uuid4()` / `gen_random_uuid()`).
- **Timestamps**: `TIMESTAMPTZ` stored in UTC everywhere (`created_at`, `updated_at`).
- **Monetary Values**: `NUMERIC(12, 2)` mapped to `decimal.Decimal` — never floating-point.
- **Normalized Domain Boundaries**: Separate tables for Hub Inventory vs Partner Inventory, Orders vs Fulfilments vs Procurement vs Deliveries, Prescriptions vs Extractions vs Reviews, and Payments vs Refunds vs Settlements.
- **Concurrency & Data Integrity**: `CHECK` constraints (`reserved_quantity >= 0`, `reserved_quantity <= total_quantity`, `quantity > 0`), unique partial indexes, and foreign keys with explicit `ON DELETE` semantics (`RESTRICT` on financial/audit/order history, `CASCADE` on child value items where appropriate).

---

## 2. Entity Relationship Diagram (Mermaid)

```mermaid
erDiagram
    USERS ||--o{ USER_ROLES : has
    ROLES ||--o{ USER_ROLES : grants
    USERS ||--o{ AUTH_SESSIONS : owns
    USERS ||--o{ PASSWORD_RESET_TOKENS : requests
    USERS ||--o| CUSTOMER_PROFILES : "profile (customer)"
    USERS ||--o| PHARMACIST_PROFILES : "profile (pharmacist)"
    USERS ||--o| PARTNER_PHARMACIES : "operates (partner)"
    USERS ||--o| DELIVERY_PARTNERS : "profile (driver)"
    CUSTOMER_PROFILES ||--o{ CUSTOMER_ADDRESSES : has

    CATEGORIES ||--o{ MEDICINES : categorizes
    MEDICINES ||--o{ MEDICINE_INGREDIENTS : contains
    MEDICINES ||--o{ MEDICINE_IMAGES : displays
    MEDICINES ||--o{ MEDICINE_BATCHES : has_batches

    INVENTORY_LOCATIONS ||--o| PARTNER_PHARMACIES : belongs_to
    INVENTORY_LOCATIONS ||--o{ HUB_INVENTORY : stores
    MEDICINE_BATCHES ||--o{ HUB_INVENTORY : stocked_in
    INVENTORY_LOCATIONS ||--o{ PARTNER_INVENTORY : stores
    PARTNER_PHARMACIES ||--o{ PARTNER_INVENTORY : owns
    MEDICINE_BATCHES ||--o{ PARTNER_INVENTORY : stocked_in
    MEDICINE_BATCHES ||--o{ INVENTORY_MOVEMENTS : logged_by
    MEDICINE_BATCHES ||--o{ INVENTORY_RESERVATIONS : reserved_in

    CUSTOMER_PROFILES ||--o{ PRESCRIPTIONS : uploads
    PRESCRIPTIONS ||--o{ PRESCRIPTION_EXTRACTIONS : parsed_into
    PRESCRIPTION_EXTRACTIONS ||--o{ PRESCRIPTION_ITEMS : yields
    MEDICINES ||--o{ PRESCRIPTION_ITEMS : matched_to
    PRESCRIPTIONS ||--o{ PRESCRIPTION_REVIEWS : reviewed_in
    PHARMACIST_PROFILES ||--o{ PRESCRIPTION_REVIEWS : authors

    CUSTOMER_PROFILES ||--o| CARTS : owns
    CARTS ||--o{ CART_ITEMS : contains
    MEDICINES ||--o{ CART_ITEMS : references

    CUSTOMER_PROFILES ||--o{ ORDERS : places
    CUSTOMER_ADDRESSES ||--o{ ORDERS : ships_to
    PRESCRIPTIONS ||--o{ ORDERS : authorizes
    ORDERS ||--o{ ORDER_ITEMS : contains
    MEDICINES ||--o{ ORDER_ITEMS : snapshots

    ORDERS ||--o{ FULFILMENTS : split_into
    INVENTORY_LOCATIONS ||--o{ FULFILMENTS : sourced_from
    PARTNER_PHARMACIES ||--o{ FULFILMENTS : fulfilled_by
    FULFILMENTS ||--o{ FULFILMENT_ITEMS : packs
    ORDER_ITEMS ||--o{ FULFILMENT_ITEMS : allocated_via

    FULFILMENTS ||--o| PROCUREMENT_REQUESTS : triggers
    PARTNER_PHARMACIES ||--o{ PROCUREMENT_REQUESTS : receives
    PROCUREMENT_REQUESTS ||--o{ PROCUREMENT_ITEMS : requests
    PROCUREMENT_REQUESTS ||--o{ PROCUREMENT_EVENTS : logs

    FULFILMENTS ||--o| DELIVERIES : dispatched_via
    DELIVERY_PARTNERS ||--o{ DELIVERIES : executes
    DELIVERIES ||--o{ DELIVERY_ASSIGNMENTS : offered_through
    DELIVERIES ||--o{ DELIVERY_LOCATIONS : tracks
    DELIVERIES ||--o{ DELIVERY_EVENTS : logs
    DELIVERIES ||--o| PROOF_OF_DELIVERY : verified_by

    ORDERS ||--o{ PAYMENTS : paid_by
    PAYMENTS ||--o{ PAYMENT_TRANSACTIONS : records
    PAYMENTS ||--o{ REFUNDS : refunded_via
    FULFILMENTS ||--o| PARTNER_SETTLEMENTS : settles
    PARTNER_PHARMACIES ||--o{ PARTNER_SETTLEMENTS : receives

    USERS ||--o{ NOTIFICATIONS : receives
    USERS ||--o{ AUDIT_LOGS : performs
```

---

## 3. Complete Schema Specification

### 3.1 Identity, Roles & Profiles

| Table | Key Columns & Types | Constraints & Indexes |
|---|---|---|
| `users` | `id` UUID PK, `email` VARCHAR(255) UNIQUE NOT NULL, `phone` VARCHAR(20) UNIQUE NOT NULL, `full_name` VARCHAR(150) NOT NULL, `password_hash` TEXT NOT NULL, `is_active` BOOLEAN DEFAULT TRUE, `is_verified` BOOLEAN DEFAULT FALSE, `last_login_at` TIMESTAMPTZ, `created_at` TIMESTAMPTZ, `updated_at` TIMESTAMPTZ | `idx_users_email`, `idx_users_phone`, `idx_users_active` |
| `roles` | `id` UUID PK, `code` VARCHAR(32) UNIQUE NOT NULL (`CUSTOMER`, `ADMIN_PHARMACIST`, `PARTNER_PHARMACY`, `DELIVERY_PARTNER`), `name` VARCHAR(80) NOT NULL, `description` TEXT, `created_at` TIMESTAMPTZ | `uq_roles_code` |
| `user_roles` | `id` UUID PK, `user_id` UUID FK -> `users.id` ON DELETE CASCADE, `role_id` UUID FK -> `roles.id` ON DELETE RESTRICT, `is_active` BOOLEAN DEFAULT TRUE, `assigned_by` UUID FK -> `users.id` NULLABLE, `assigned_at` TIMESTAMPTZ | `uq_user_role (user_id, role_id)`, `idx_user_roles_user` |
| `auth_sessions` | `id` UUID PK, `user_id` UUID FK -> `users.id` ON DELETE CASCADE, `refresh_token_hash` VARCHAR(128) UNIQUE NOT NULL, `device_info` VARCHAR(255), `ip_address` VARCHAR(64), `expires_at` TIMESTAMPTZ NOT NULL, `revoked_at` TIMESTAMPTZ NULLABLE, `created_at` TIMESTAMPTZ | `idx_auth_sessions_user`, `idx_auth_sessions_exp` |
| `password_reset_tokens` | `id` UUID PK, `user_id` UUID FK -> `users.id` ON DELETE CASCADE, `token_hash` VARCHAR(128) UNIQUE NOT NULL, `expires_at` TIMESTAMPTZ NOT NULL, `used_at` TIMESTAMPTZ NULLABLE, `created_at` TIMESTAMPTZ | `idx_prt_user`, `idx_prt_exp` |
| `customer_profiles` | `id` UUID PK, `user_id` UUID UNIQUE FK -> `users.id` ON DELETE CASCADE, `date_of_birth` DATE NULLABLE, `blood_group` VARCHAR(8) NULLABLE, `allergies_notes` TEXT NULLABLE, `preferred_theme` VARCHAR(16) DEFAULT `'dark'`, `created_at` TIMESTAMPTZ, `updated_at` TIMESTAMPTZ | `uq_customer_profile_user` |
| `customer_addresses` | `id` UUID PK, `customer_id` UUID FK -> `customer_profiles.id` ON DELETE CASCADE, `label` VARCHAR(50) NOT NULL (`Home`, `Work`, `Parents`), `recipient_name` VARCHAR(120) NOT NULL, `recipient_phone` VARCHAR(20) NOT NULL, `address_line1` VARCHAR(255) NOT NULL, `address_line2` VARCHAR(255) NULLABLE, `landmark` VARCHAR(150) NULLABLE, `city` VARCHAR(100) NOT NULL, `state` VARCHAR(100) NOT NULL, `postal_code` VARCHAR(20) NOT NULL, `country` VARCHAR(60) DEFAULT `'India'`, `latitude` NUMERIC(9,6) NULLABLE, `longitude` NUMERIC(9,6) NULLABLE, `is_default` BOOLEAN DEFAULT FALSE, `created_at` TIMESTAMPTZ, `updated_at` TIMESTAMPTZ | `idx_addr_customer`, partial unique index `uq_default_addr_per_customer` WHERE `is_default = TRUE` |
| `pharmacist_profiles` | `id` UUID PK, `user_id` UUID UNIQUE FK -> `users.id` ON DELETE CASCADE, `registration_number` VARCHAR(80) UNIQUE NOT NULL, `licensing_authority` VARCHAR(120) NOT NULL, `qualification` VARCHAR(120), `is_authorized_reviewer` BOOLEAN DEFAULT TRUE, `verified_at` TIMESTAMPTZ, `created_at` TIMESTAMPTZ, `updated_at` TIMESTAMPTZ | `uq_pharmacist_reg` |
| `partner_pharmacies` | `id` UUID PK, `owner_user_id` UUID UNIQUE FK -> `users.id` ON DELETE RESTRICT, `pharmacy_name` VARCHAR(180) NOT NULL, `legal_entity_name` VARCHAR(200) NOT NULL, `drug_license_number` VARCHAR(80) UNIQUE NOT NULL, `gst_number` VARCHAR(32) NULLABLE, `contact_phone` VARCHAR(20) NOT NULL, `contact_email` VARCHAR(255) NOT NULL, `address_line1` VARCHAR(255) NOT NULL, `city` VARCHAR(100) NOT NULL, `state` VARCHAR(100) NOT NULL, `postal_code` VARCHAR(20) NOT NULL, `latitude` NUMERIC(9,6) NOT NULL, `longitude` NUMERIC(9,6) NOT NULL, `verification_status` VARCHAR(24) DEFAULT `'PENDING'` (`PENDING`,`APPROVED`,`SUSPENDED`,`REJECTED`), `operating_status` VARCHAR(24) DEFAULT `'CLOSED'` (`OPEN`,`BUSY`,`CLOSED`), `operating_hours_json` JSONB, `verified_by` UUID FK -> `users.id` NULLABLE, `verified_at` TIMESTAMPTZ NULLABLE, `rejection_reason` TEXT NULLABLE, `created_at` TIMESTAMPTZ, `updated_at` TIMESTAMPTZ | `idx_partner_status`, `idx_partner_city_coords (city, latitude, longitude)` |
| `delivery_partners` | `id` UUID PK, `user_id` UUID UNIQUE FK -> `users.id` ON DELETE RESTRICT, `vehicle_type` VARCHAR(24) NOT NULL (`BIKE`,`SCOOTER`,`EV`,`CAR`), `vehicle_registration` VARCHAR(32) NOT NULL, `driving_license_number` VARCHAR(64) UNIQUE NOT NULL, `verification_status` VARCHAR(24) DEFAULT `'PENDING'`, `availability_status` VARCHAR(24) DEFAULT `'OFFLINE'` (`OFFLINE`,`ONLINE`,`ON_DELIVERY`,`SUSPENDED`), `current_latitude` NUMERIC(9,6) NULLABLE, `current_longitude` NUMERIC(9,6) NULLABLE, `last_location_at` TIMESTAMPTZ NULLABLE, `verified_by` UUID FK -> `users.id` NULLABLE, `verified_at` TIMESTAMPTZ NULLABLE, `created_at` TIMESTAMPTZ, `updated_at` TIMESTAMPTZ | `idx_driver_availability (verification_status, availability_status)` |

### 3.2 Medicine Catalogue

| Table | Key Columns & Types | Constraints & Indexes |
|---|---|---|
| `categories` | `id` UUID PK, `name` VARCHAR(100) UNIQUE NOT NULL, `slug` VARCHAR(100) UNIQUE NOT NULL, `description` TEXT, `icon_name` VARCHAR(64), `sort_order` INT DEFAULT 0, `is_active` BOOLEAN DEFAULT TRUE, `created_at` TIMESTAMPTZ | `idx_cat_active_sort (is_active, sort_order)` |
| `medicines` | `id` UUID PK, `category_id` UUID FK -> `categories.id` ON DELETE RESTRICT, `sku` VARCHAR(64) UNIQUE NOT NULL, `brand_name` VARCHAR(180) NOT NULL, `generic_name` VARCHAR(180) NOT NULL, `strength` VARCHAR(64) NOT NULL, `dosage_form` VARCHAR(64) NOT NULL (`TABLET`,`CAPSULE`,`SYRUP`,`INJECTION`,`INHALER`,`CREAM`,`DROPS`,`POWDER`), `pack_size` VARCHAR(64) NOT NULL (`Strip of 10 tablets`), `manufacturer` VARCHAR(160) NOT NULL, `description` TEXT, `storage_instructions` VARCHAR(255), `mrp` NUMERIC(12,2) NOT NULL, `selling_price` NUMERIC(12,2) NOT NULL, `rx_required` BOOLEAN NOT NULL DEFAULT FALSE, `schedule_class` VARCHAR(16) DEFAULT `'OTC'` (`OTC`,`H`,`H1`,`X`), `is_active` BOOLEAN DEFAULT TRUE, `created_at` TIMESTAMPTZ, `updated_at` TIMESTAMPTZ | `CHECK (mrp >= 0 AND selling_price >= 0 AND selling_price <= mrp)`, GIN trigram / B-tree indexes on `brand_name`, `generic_name`, `(dosage_form, strength)` |
| `medicine_ingredients` | `id` UUID PK, `medicine_id` UUID FK -> `medicines.id` ON DELETE CASCADE, `ingredient_name` VARCHAR(160) NOT NULL, `strength_value` VARCHAR(64) NOT NULL, `is_primary` BOOLEAN DEFAULT TRUE | `idx_med_ing_med`, `idx_med_ing_name` |
| `medicine_images` | `id` UUID PK, `medicine_id` UUID FK -> `medicines.id` ON DELETE CASCADE, `image_url` TEXT NOT NULL, `alt_text` VARCHAR(160), `is_primary` BOOLEAN DEFAULT FALSE, `sort_order` INT DEFAULT 0 | `idx_med_img_med` |
| `medicine_batches` | `id` UUID PK, `medicine_id` UUID FK -> `medicines.id` ON DELETE RESTRICT, `batch_number` VARCHAR(80) NOT NULL, `manufactured_date` DATE NULLABLE, `expiry_date` DATE NOT NULL, `is_recalled` BOOLEAN DEFAULT FALSE, `created_at` TIMESTAMPTZ | `uq_med_batch (medicine_id, batch_number)`, `idx_batch_expiry (medicine_id, expiry_date)` |

### 3.3 Inventory, Movements & Reservations

> **Invariant**: `available_quantity` is derived directly via PostgreSQL generated column `GENERATED ALWAYS AS (total_quantity - reserved_quantity) STORED` (or SQLAlchemy hybrid/DB expression backed by `CHECK (reserved_quantity >= 0 AND total_quantity >= 0 AND reserved_quantity <= total_quantity)`). Hub and Partner stocks remain strictly separated.

| Table | Key Columns & Types | Constraints & Indexes |
|---|---|---|
| `inventory_locations` | `id` UUID PK, `location_type` VARCHAR(16) NOT NULL (`HUB`,`PARTNER`), `partner_pharmacy_id` UUID UNIQUE FK -> `partner_pharmacies.id` NULLABLE, `code` VARCHAR(40) UNIQUE NOT NULL, `name` VARCHAR(180) NOT NULL, `address` TEXT NOT NULL, `latitude` NUMERIC(9,6) NOT NULL, `longitude` NUMERIC(9,6) NOT NULL, `is_active` BOOLEAN DEFAULT TRUE, `created_at` TIMESTAMPTZ | `CHECK ((location_type = 'HUB' AND partner_pharmacy_id IS NULL) OR (location_type = 'PARTNER' AND partner_pharmacy_id IS NOT NULL))` |
| `hub_inventory` | `id` UUID PK, `location_id` UUID FK -> `inventory_locations.id` ON DELETE RESTRICT, `medicine_id` UUID FK -> `medicines.id` ON DELETE RESTRICT, `batch_id` UUID FK -> `medicine_batches.id` ON DELETE RESTRICT, `total_quantity` INT NOT NULL, `reserved_quantity` INT NOT NULL DEFAULT 0, `available_quantity` INT GENERATED ALWAYS AS (total_quantity - reserved_quantity) STORED, `reorder_threshold` INT NOT NULL DEFAULT 20, `unit_cost` NUMERIC(12,2) NOT NULL, `updated_at` TIMESTAMPTZ | `uq_hub_loc_med_batch (location_id, medicine_id, batch_id)`, `CHECK (total_quantity >= 0 AND reserved_quantity >= 0 AND reserved_quantity <= total_quantity)`, `idx_hub_inv_med (medicine_id, available_quantity)` |
| `partner_inventory` | `id` UUID PK, `partner_pharmacy_id` UUID FK -> `partner_pharmacies.id` ON DELETE RESTRICT, `location_id` UUID FK -> `inventory_locations.id` ON DELETE RESTRICT, `medicine_id` UUID FK -> `medicines.id` ON DELETE RESTRICT, `batch_id` UUID FK -> `medicine_batches.id` ON DELETE RESTRICT, `total_quantity` INT NOT NULL, `reserved_quantity` INT NOT NULL DEFAULT 0, `available_quantity` INT GENERATED ALWAYS AS (total_quantity - reserved_quantity) STORED, `partner_price` NUMERIC(12,2) NOT NULL, `is_available` BOOLEAN NOT NULL DEFAULT TRUE, `updated_at` TIMESTAMPTZ | `uq_partner_med_batch (partner_pharmacy_id, medicine_id, batch_id)`, `CHECK (total_quantity >= 0 AND reserved_quantity >= 0 AND reserved_quantity <= total_quantity AND partner_price >= 0)`, `idx_partner_inv_med (medicine_id, is_available, available_quantity)` |
| `inventory_movements` | `id` UUID PK, `source_type` VARCHAR(16) NOT NULL (`HUB`,`PARTNER`), `inventory_location_id` UUID FK -> `inventory_locations.id`, `medicine_id` UUID FK -> `medicines.id`, `batch_id` UUID FK -> `medicine_batches.id`, `movement_type` VARCHAR(24) NOT NULL (`STOCK_IN`,`RESERVE`,`RELEASE`,`DEDUCT`,`ADJUST`,`EXPIRE_WRITEOFF`,`RETURN`), `quantity_delta` INT NOT NULL, `reserved_delta` INT NOT NULL DEFAULT 0, `balance_total_after` INT NOT NULL, `balance_reserved_after` INT NOT NULL, `reference_type` VARCHAR(40), `reference_id` UUID NULLABLE, `actor_user_id` UUID FK -> `users.id` NULLABLE, `notes` TEXT, `created_at` TIMESTAMPTZ | `idx_mov_med_time (medicine_id, created_at DESC)`, `idx_mov_ref (reference_type, reference_id)` |
| `inventory_reservations` | `id` UUID PK, `source_type` VARCHAR(16) NOT NULL (`HUB`,`PARTNER`), `hub_inventory_id` UUID FK -> `hub_inventory.id` NULLABLE, `partner_inventory_id` UUID FK -> `partner_inventory.id` NULLABLE, `batch_id` UUID FK -> `medicine_batches.id`, `order_id` UUID FK -> `orders.id`, `order_item_id` UUID FK -> `order_items.id`, `fulfilment_id` UUID FK -> `fulfilments.id` NULLABLE, `quantity` INT NOT NULL, `status` VARCHAR(20) NOT NULL DEFAULT `'ACTIVE'` (`ACTIVE`,`COMMITTED`,`RELEASED`,`EXPIRED`), `expires_at` TIMESTAMPTZ NULLABLE, `released_at` TIMESTAMPTZ NULLABLE, `created_at` TIMESTAMPTZ, `updated_at` TIMESTAMPTZ | `CHECK (quantity > 0)`, `CHECK ((hub_inventory_id IS NOT NULL AND partner_inventory_id IS NULL) OR (hub_inventory_id IS NULL AND partner_inventory_id IS NOT NULL))`, `idx_res_order (order_id, status)` |

### 3.4 Prescriptions & Clinical Review

| Table | Key Columns & Types | Constraints & Indexes |
|---|---|---|
| `prescriptions` | `id` UUID PK, `customer_id` UUID FK -> `customer_profiles.id`, `file_storage_key` VARCHAR(512) NOT NULL, `original_filename` VARCHAR(255) NOT NULL, `mime_type` VARCHAR(100) NOT NULL, `file_size_bytes` INT NOT NULL, `sha256_hash` VARCHAR(64) NOT NULL, `status` VARCHAR(32) NOT NULL DEFAULT `'UPLOADED'`, `replaced_from_prescription_id` UUID FK -> `prescriptions.id` NULLABLE, `customer_notes` TEXT NULLABLE, `created_at` TIMESTAMPTZ, `updated_at` TIMESTAMPTZ | `idx_rx_customer (customer_id, created_at DESC)`, `idx_rx_status (status, created_at)` |
| `prescription_extractions` | `id` UUID PK, `prescription_id` UUID FK -> `prescriptions.id` ON DELETE CASCADE, `engine` VARCHAR(24) NOT NULL (`GEMINI`,`TESSERACT`), `model_name` VARCHAR(80), `doctor_name` VARCHAR(160) NULLABLE, `doctor_registration_no` VARCHAR(80) NULLABLE, `clinic_name` VARCHAR(180) NULLABLE, `patient_name` VARCHAR(160) NULLABLE, `prescribed_date` DATE NULLABLE, `overall_confidence` NUMERIC(4,3) NULLABLE, `warnings_json` JSONB NOT NULL DEFAULT `'[]'`, `raw_response_json` JSONB NOT NULL, `created_at` TIMESTAMPTZ | `idx_rx_ext_rx (prescription_id, created_at DESC)` |
| `prescription_items` | `id` UUID PK, `extraction_id` UUID FK -> `prescription_extractions.id` ON DELETE CASCADE, `prescription_id` UUID FK -> `prescriptions.id` ON DELETE CASCADE, `raw_line` TEXT NULLABLE, `extracted_medicine_name` VARCHAR(200) NULLABLE, `extracted_strength` VARCHAR(64) NULLABLE, `extracted_dosage_form` VARCHAR(64) NULLABLE, `dosage` VARCHAR(80) NULLABLE, `frequency` VARCHAR(80) NULLABLE, `duration` VARCHAR(80) NULLABLE, `quantity` INT NULLABLE, `confidence` NUMERIC(4,3) NULLABLE, `matched_medicine_id` UUID FK -> `medicines.id` NULLABLE, `match_score` NUMERIC(4,3) NULLABLE, `pharmacist_medicine_id` UUID FK -> `medicines.id` NULLABLE, `pharmacist_corrected_name` VARCHAR(200) NULLABLE, `pharmacist_corrected_strength` VARCHAR(64) NULLABLE, `pharmacist_corrected_quantity` INT NULLABLE, `is_confirmed_by_pharmacist` BOOLEAN DEFAULT FALSE | `idx_rx_items_rx (prescription_id)` |
| `prescription_reviews` | `id` UUID PK, `prescription_id` UUID FK -> `prescriptions.id` ON DELETE RESTRICT, `pharmacist_id` UUID FK -> `pharmacist_profiles.id` ON DELETE RESTRICT, `decision` VARCHAR(32) NOT NULL (`APPROVED`,`REJECTED`,`CLARIFICATION_REQUIRED`), `remarks` TEXT NOT NULL, `reviewed_at` TIMESTAMPTZ NOT NULL | `idx_rx_rev_rx (prescription_id, reviewed_at DESC)` |

### 3.5 Cart, Orders, Fulfilment & Procurement

| Table | Key Columns & Types | Constraints & Indexes |
|---|---|---|
| `carts` | `id` UUID PK, `customer_id` UUID UNIQUE FK -> `customer_profiles.id` ON DELETE CASCADE, `updated_at` TIMESTAMPTZ | `uq_cart_customer` |
| `cart_items` | `id` UUID PK, `cart_id` UUID FK -> `carts.id` ON DELETE CASCADE, `medicine_id` UUID FK -> `medicines.id` ON DELETE RESTRICT, `quantity` INT NOT NULL, `created_at` TIMESTAMPTZ, `updated_at` TIMESTAMPTZ | `uq_cart_med (cart_id, medicine_id)`, `CHECK (quantity > 0)` |
| `orders` | `id` UUID PK, `order_number` VARCHAR(32) UNIQUE NOT NULL, `customer_id` UUID FK -> `customer_profiles.id` ON DELETE RESTRICT, `delivery_address_id` UUID FK -> `customer_addresses.id` ON DELETE RESTRICT, `prescription_id` UUID FK -> `prescriptions.id` NULLABLE, `handover_mode` VARCHAR(24) NOT NULL (`DOORSTEP`,`MEET_AT_LOCATION`), `meet_latitude` NUMERIC(9,6) NULLABLE, `meet_longitude` NUMERIC(9,6) NULLABLE, `meet_landmark` VARCHAR(200) NULLABLE, `status` VARCHAR(32) NOT NULL, `requires_prescription` BOOLEAN NOT NULL DEFAULT FALSE, `payment_method` VARCHAR(24) NOT NULL (`COD`,`SIMULATED`,`GATEWAY`), `payment_status` VARCHAR(24) NOT NULL DEFAULT `'PENDING'`, `subtotal_amount` NUMERIC(12,2) NOT NULL, `delivery_fee` NUMERIC(12,2) NOT NULL DEFAULT 0, `discount_amount` NUMERIC(12,2) NOT NULL DEFAULT 0, `total_amount` NUMERIC(12,2) NOT NULL, `cancellation_reason` TEXT NULLABLE, `cancelled_by` UUID FK -> `users.id` NULLABLE, `created_at` TIMESTAMPTZ, `updated_at` TIMESTAMPTZ | `idx_orders_customer (customer_id, created_at DESC)`, `idx_orders_status (status, created_at)` |
| `order_items` | `id` UUID PK, `order_id` UUID FK -> `orders.id` ON DELETE CASCADE, `medicine_id` UUID FK -> `medicines.id` ON DELETE RESTRICT, `medicine_name_snapshot` VARCHAR(200) NOT NULL, `strength_snapshot` VARCHAR(64) NOT NULL, `dosage_form_snapshot` VARCHAR(64) NOT NULL, `rx_required_snapshot` BOOLEAN NOT NULL, `unit_price` NUMERIC(12,2) NOT NULL, `quantity` INT NOT NULL, `line_total` NUMERIC(12,2) NOT NULL | `CHECK (quantity > 0 AND unit_price >= 0)` |
| `fulfilments` | `id` UUID PK, `package_code` VARCHAR(40) UNIQUE NOT NULL, `order_id` UUID FK -> `orders.id` ON DELETE RESTRICT, `source_type` VARCHAR(16) NOT NULL (`HUB`,`PARTNER`), `inventory_location_id` UUID FK -> `inventory_locations.id` ON DELETE RESTRICT, `partner_pharmacy_id` UUID FK -> `partner_pharmacies.id` NULLABLE, `status` VARCHAR(36) NOT NULL, `package_subtotal` NUMERIC(12,2) NOT NULL DEFAULT 0, `failure_reason` TEXT NULLABLE, `created_at` TIMESTAMPTZ, `updated_at` TIMESTAMPTZ | `idx_ful_order (order_id)`, `idx_ful_partner (partner_pharmacy_id, status)` |
| `fulfilment_items` | `id` UUID PK, `fulfilment_id` UUID FK -> `fulfilments.id` ON DELETE CASCADE, `order_item_id` UUID FK -> `order_items.id` ON DELETE RESTRICT, `medicine_id` UUID FK -> `medicines.id` ON DELETE RESTRICT, `batch_id` UUID FK -> `medicine_batches.id` NULLABLE, `quantity` INT NOT NULL, `unit_price` NUMERIC(12,2) NOT NULL | `CHECK (quantity > 0)` |
| `procurement_requests` | `id` UUID PK, `request_code` VARCHAR(32) UNIQUE NOT NULL, `fulfilment_id` UUID UNIQUE FK -> `fulfilments.id` ON DELETE RESTRICT, `order_id` UUID FK -> `orders.id` ON DELETE RESTRICT, `partner_pharmacy_id` UUID FK -> `partner_pharmacies.id` ON DELETE RESTRICT, `requested_by_admin_id` UUID FK -> `users.id` ON DELETE RESTRICT, `status` VARCHAR(32) NOT NULL, `expires_at` TIMESTAMPTZ NOT NULL, `partner_remarks` TEXT NULLABLE, `responded_at` TIMESTAMPTZ NULLABLE, `created_at` TIMESTAMPTZ, `updated_at` TIMESTAMPTZ | `idx_proc_partner_status (partner_pharmacy_id, status)` |
| `procurement_items` | `id` UUID PK, `procurement_request_id` UUID FK -> `procurement_requests.id` ON DELETE CASCADE, `order_item_id` UUID FK -> `order_items.id` ON DELETE RESTRICT, `medicine_id` UUID FK -> `medicines.id` ON DELETE RESTRICT, `requested_qty` INT NOT NULL, `confirmed_qty` INT NULLABLE, `confirmed_unit_price` NUMERIC(12,2) NULLABLE, `batch_id` UUID FK -> `medicine_batches.id` NULLABLE | `CHECK (requested_qty > 0)` |
| `procurement_events` | `id` UUID PK, `procurement_request_id` UUID FK -> `procurement_requests.id` ON DELETE CASCADE, `event_type` VARCHAR(40) NOT NULL, `actor_user_id` UUID FK -> `users.id` NULLABLE, `metadata_json` JSONB DEFAULT `'{}'`, `created_at` TIMESTAMPTZ | `idx_proc_events_req (procurement_request_id, created_at)` |

### 3.6 Delivery, Tracking, Payments, Notifications & Audit

| Table | Key Columns & Types | Constraints & Indexes |
|---|---|---|
| `deliveries` | `id` UUID PK, `delivery_code` VARCHAR(32) UNIQUE NOT NULL, `fulfilment_id` UUID UNIQUE FK -> `fulfilments.id` ON DELETE RESTRICT, `order_id` UUID FK -> `orders.id` ON DELETE RESTRICT, `delivery_partner_id` UUID FK -> `delivery_partners.id` NULLABLE, `pickup_type` VARCHAR(16) NOT NULL (`HUB`,`PARTNER`), `pickup_location_id` UUID FK -> `inventory_locations.id`, `handover_mode` VARCHAR(24) NOT NULL, `pickup_latitude` NUMERIC(9,6) NOT NULL, `pickup_longitude` NUMERIC(9,6) NOT NULL, `drop_latitude` NUMERIC(9,6) NOT NULL, `drop_longitude` NUMERIC(9,6) NOT NULL, `status` VARCHAR(32) NOT NULL, `estimated_distance_m` INT NULLABLE, `estimated_duration_s` INT NULLABLE, `last_known_latitude` NUMERIC(9,6) NULLABLE, `last_known_longitude` NUMERIC(9,6) NULLABLE, `last_location_at` TIMESTAMPTZ NULLABLE, `assigned_at` TIMESTAMPTZ NULLABLE, `picked_up_at` TIMESTAMPTZ NULLABLE, `delivered_at` TIMESTAMPTZ NULLABLE, `created_at` TIMESTAMPTZ, `updated_at` TIMESTAMPTZ | `idx_del_driver_status (delivery_partner_id, status)`, `idx_del_order (order_id)` |
| `delivery_assignments` | `id` UUID PK, `delivery_id` UUID FK -> `deliveries.id` ON DELETE CASCADE, `delivery_partner_id` UUID FK -> `delivery_partners.id`, `assigned_by_admin_id` UUID FK -> `users.id`, `status` VARCHAR(24) NOT NULL (`OFFERED`,`ACCEPTED`,`REJECTED`,`CANCELLED`,`SUPERSEDED`), `rejection_reason` TEXT NULLABLE, `responded_at` TIMESTAMPTZ NULLABLE, `created_at` TIMESTAMPTZ | `idx_del_assign_del (delivery_id, created_at DESC)` |
| `delivery_locations` | `id` UUID PK, `delivery_id` UUID FK -> `deliveries.id` ON DELETE CASCADE, `delivery_partner_id` UUID FK -> `delivery_partners.id`, `latitude` NUMERIC(9,6) NOT NULL, `longitude` NUMERIC(9,6) NOT NULL, `heading` NUMERIC(6,2) NULLABLE, `speed_mps` NUMERIC(6,2) NULLABLE, `accuracy_m` NUMERIC(6,2) NULLABLE, `recorded_at` TIMESTAMPTZ NOT NULL | `idx_del_loc_del_time (delivery_id, recorded_at DESC)` (throttled breadcrumbs only) |
| `delivery_events` | `id` UUID PK, `delivery_id` UUID FK -> `deliveries.id` ON DELETE CASCADE, `event_type` VARCHAR(40) NOT NULL, `actor_user_id` UUID FK -> `users.id` NULLABLE, `latitude` NUMERIC(9,6) NULLABLE, `longitude` NUMERIC(9,6) NULLABLE, `metadata_json` JSONB DEFAULT `'{}'`, `created_at` TIMESTAMPTZ | `idx_del_events_del (delivery_id, created_at)` |
| `proof_of_delivery` | `id` UUID PK, `delivery_id` UUID UNIQUE FK -> `deliveries.id` ON DELETE CASCADE, `otp_hash` VARCHAR(255) NOT NULL, `otp_expires_at` TIMESTAMPTZ NOT NULL, `attempts_used` INT NOT NULL DEFAULT 0, `max_attempts` INT NOT NULL DEFAULT 5, `locked_until` TIMESTAMPTZ NULLABLE, `verified_at` TIMESTAMPTZ NULLABLE, `verified_by_driver_id` UUID FK -> `delivery_partners.id` NULLABLE, `signature_storage_key` VARCHAR(512) NULLABLE, `receiver_name` VARCHAR(120) NULLABLE, `created_at` TIMESTAMPTZ | `CHECK (attempts_used >= 0 AND max_attempts > 0)` |
| `payments` | `id` UUID PK, `order_id` UUID FK -> `orders.id` ON DELETE RESTRICT, `idempotency_key` VARCHAR(128) UNIQUE NOT NULL, `method` VARCHAR(24) NOT NULL (`COD`,`SIMULATED`,`GATEWAY`), `amount` NUMERIC(12,2) NOT NULL, `currency` VARCHAR(3) NOT NULL DEFAULT `'INR'`, `status` VARCHAR(24) NOT NULL (`PENDING`,`AUTHORIZED`,`CAPTURED`,`FAILED`,`REFUND_PENDING`,`REFUNDED`), `gateway_order_ref` VARCHAR(128) NULLABLE, `created_at` TIMESTAMPTZ, `updated_at` TIMESTAMPTZ | `idx_pay_order (order_id)` |
| `payment_transactions` | `id` UUID PK, `payment_id` UUID FK -> `payments.id` ON DELETE CASCADE, `external_event_id` VARCHAR(128) UNIQUE NULLABLE, `tx_type` VARCHAR(24) NOT NULL (`CHARGE`,`CAPTURE`,`WEBHOOK`,`COD_COLLECTION`), `status` VARCHAR(24) NOT NULL, `amount` NUMERIC(12,2) NOT NULL, `signature_verified` BOOLEAN DEFAULT FALSE, `raw_payload_json` JSONB DEFAULT `'{}'`, `created_at` TIMESTAMPTZ | `uq_pay_tx_ext_event` (prevents duplicate webhook processing) |
| `refunds` | `id` UUID PK, `payment_id` UUID FK -> `payments.id` ON DELETE RESTRICT, `order_id` UUID FK -> `orders.id` ON DELETE RESTRICT, `amount` NUMERIC(12,2) NOT NULL, `reason` TEXT NOT NULL, `status` VARCHAR(24) NOT NULL (`PENDING`,`PROCESSED`,`FAILED`), `initiated_by` UUID FK -> `users.id`, `external_refund_ref` VARCHAR(128) NULLABLE, `processed_at` TIMESTAMPTZ NULLABLE, `created_at` TIMESTAMPTZ | `idx_refund_order (order_id)` |
| `partner_settlements` | `id` UUID PK, `partner_pharmacy_id` UUID FK -> `partner_pharmacies.id` ON DELETE RESTRICT, `fulfilment_id` UUID UNIQUE FK -> `fulfilments.id` ON DELETE RESTRICT, `procurement_request_id` UUID FK -> `procurement_requests.id`, `gross_amount` NUMERIC(12,2) NOT NULL, `commission_amount` NUMERIC(12,2) NOT NULL, `net_payable` NUMERIC(12,2) NOT NULL, `status` VARCHAR(24) NOT NULL DEFAULT `'PENDING'` (`PENDING`,`APPROVED`,`SETTLED`), `settled_at` TIMESTAMPTZ NULLABLE, `created_at` TIMESTAMPTZ | `idx_settlement_partner (partner_pharmacy_id, status)` |
| `notifications` | `id` UUID PK, `user_id` UUID FK -> `users.id` ON DELETE CASCADE, `title` VARCHAR(160) NOT NULL, `body` TEXT NOT NULL, `category` VARCHAR(40) NOT NULL, `reference_type` VARCHAR(40) NULLABLE, `reference_id` UUID NULLABLE, `is_read` BOOLEAN DEFAULT FALSE, `read_at` TIMESTAMPTZ NULLABLE, `created_at` TIMESTAMPTZ | `idx_notif_user_unread (user_id, is_read, created_at DESC)` |
| `audit_logs` | `id` UUID PK, `actor_user_id` UUID FK -> `users.id` NULLABLE, `actor_role` VARCHAR(32) NULLABLE, `action` VARCHAR(80) NOT NULL, `resource_type` VARCHAR(64) NOT NULL, `resource_id` VARCHAR(64) NULLABLE, `before_state` JSONB NULLABLE, `after_state` JSONB NULLABLE, `ip_address` VARCHAR(64) NULLABLE, `request_id` VARCHAR(64) NULLABLE, `created_at` TIMESTAMPTZ NOT NULL | `idx_audit_resource (resource_type, resource_id)`, `idx_audit_actor_time (actor_user_id, created_at DESC)` |
| `application_settings` | `key` VARCHAR(100) PK, `value_json` JSONB NOT NULL, `description` TEXT, `updated_by` UUID FK -> `users.id` NULLABLE, `updated_at` TIMESTAMPTZ | `PK (key)` |
