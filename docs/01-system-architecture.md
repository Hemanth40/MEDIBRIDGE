# MediBridge — System Architecture

## 1. Executive Summary & Architectural Style

MediBridge is an AI-assisted, multi-pharmacy medicine ordering, inventory, fulfilment, and live delivery ecosystem connecting four distinct actors through a unified mobile application and a modular monolithic backend:

1. **Customer** — medicine discovery, prescription upload, cart/checkout (doorstep or meet-at-location), multi-package order tracking, history/refunds.
2. **Admin / Pharmacist** — central hub operator and licensed clinical reviewer: prescription verification (human-in-the-loop over AI extraction), medicine catalogue, hub batch inventory, mixed-source order allocation, partner onboarding/governance, and operational reporting.
3. **Partner Pharmacy** — verified external pharmacy fulfilling direct-to-customer sourcing requests, managing local batch stock/pricing, confirming availability, and handing off verified packages to assigned delivery partners.
4. **Delivery Partner** — map-first courier picking up packages from either the Central Hub or a Partner Pharmacy and delivering directly to the customer with in-app open-source navigation, live telemetry, and backend-verified OTP proof of delivery.

### Core Architectural Choices

| Concern | Decision | Rationale |
|---|---|---|
| **Mobile Client** | Expo (SDK 58+) + React Native + TypeScript + Expo Router | Single cross-platform codebase (Android-first, iOS-compatible), native camera/location/secure-store, dev-client support for MapLibre & background location. |
| **Backend Style** | **Modular Monolith** (Python 3.11 + FastAPI + Uvicorn) | Enforces clear domain boundaries without premature microservice network/deployment overhead; supports ACID transactions across orders, inventory, and fulfilment. |
| **Database** | **Neon PostgreSQL** (SQLAlchemy 2.0 async + Alembic) | Serverless PostgreSQL free tier, full ACID transactions, `UUID`, `NUMERIC`, `CHECK` constraints, and `SELECT ... FOR UPDATE` row locking to prevent stock overselling. |
| **AI Extraction** | **Gemini API** (`google-genai` SDK, Pydantic structured output) + **Tesseract OCR** fallback | Multimodal image/PDF understanding with strict nullable Pydantic validation; Tesseract provides a zero-cost fallback when Gemini quota is unavailable. |
| **Maps & Routing** | **MapLibre React Native** + **OpenFreeMap / OSM tiles** + **OSRM** | ₹0 open-source mapping stack with custom dark/light styles, no Google Maps lock-in, and self-hostable OSRM routing endpoint. |
| **Real-Time** | **FastAPI WebSockets** + room-level JWT authorization | Low-latency live delivery tracking, partner sourcing alerts, and pharmacist queue updates without paid push-broker dependencies. |
| **Payments & Alerts** | COD + Simulated Payment + Signature-verified Gateway Test Mode; In-App + Expo Notifications | ₹0 initial development cost while maintaining production-grade idempotency, webhook verification, and settlement/refund ledgers. |

---

## 2. High-Level System Topology

```mermaid
flowchart LR
    subgraph Mobile["Expo React Native App (Android-first / iOS)"]
        C["Customer Experience"]
        A["Admin / Pharmacist Experience"]
        P["Partner Pharmacy Experience"]
        D["Delivery Partner Experience"]
        LocalStore["SecureStore + TanStack Query Cache + Offline Queue"]
        MapClient["MapLibre RN + Expo Location FG/BG"]
    end

    subgraph Backend["FastAPI Modular Monolith (Python 3.11)"]
        API["REST API (/api/v1/*) + RBAC Guards + Rate Limiter"]
        WS["Authenticated WebSocket Hub (/ws/*)"]
        Services["Domain Services\n(Auth, Medicines, Rx, Inventory, Orders,\nFulfilment, Partners, Procurement, Delivery, Payments)"]
        LocCache["In-Memory / Pluggable Hot Location Cache\n(Throttled DB Persistence)"]
    end

    subgraph DataAndExternal["Storage, Data & Open/Free External Services"]
        Neon[("Neon PostgreSQL\n(ACID + Row Locks + Alembic)")]
        FileStore[("Private Prescription & POD Storage\n(Local Volume / S3-Compatible)")]
        Gemini["Gemini API\n(Multimodal Extraction)"]
        Tesseract["Tesseract OCR\n(Local Fallback)"]
        Tiles["OpenFreeMap / Self-Hosted Tile Style"]
        OSRM["Self-Hosted OSRM / Open Routing Service"]
    end

    C & A & P & D --> API
    C & A & P & D <--> WS
    MapClient --> Tiles
    API --> Services
    WS --> LocCache
    Services --> Neon
    Services --> FileStore
    Services --> Gemini
    Services --> Tesseract
    Services --> OSRM
    LocCache --> Neon
```

---

## 3. Security & Trust Boundaries

1. **Zero-Trust Client Assumption**: Role visibility in Expo Router is strictly UX convenience. Every REST endpoint and WebSocket room enforces server-side JWT verification, active user check, and role/resource ownership validation (`require_roles(...)` + resource scoping such as `partner_pharmacy_id == current_partner.id` or `delivery_partner_id == current_driver.id`).
2. **Credential Isolation**: `GEMINI_API_KEY`, `DATABASE_URL`, `JWT_SECRET_KEY`, and payment webhook secrets live exclusively in backend environment variables (`.env`, never committed, never shipped to the Expo bundle).
3. **Private Prescription & Proof Storage**: Uploaded prescription images/PDFs and optional POD signatures are stored outside any static public web root. Access requires authenticated API authorization (the owning customer or an authorized pharmacist/admin) via streamed authorized downloads or short-lived signed tokens.
4. **Human-in-the-Loop Clinical Safety**: AI extraction is strictly advisory. Gemini outputs are validated with Pydantic where missing attributes remain `null`. Only a verified Pharmacist (`ADMIN_PHARMACIST`) can approve, reject, or request clarification on a prescription, and every clinical decision is immutably logged in `prescription_reviews` and `audit_logs`.
5. **Financial & Concurrency Integrity**: Money fields use `NUMERIC(12, 2)` (`Decimal` in Python). Stock reservations use `SELECT ... FOR UPDATE` with deterministic lock ordering inside PostgreSQL transactions. Payment webhooks verify HMAC signatures and enforce idempotency keys.

---

## 4. Free-First (₹0) Strategy & Production Path

| Layer | Free / Dev Configuration | Production Scaling Path |
|---|---|---|
| **Database** | Neon PostgreSQL Free Tier (1 GB storage, 100 CU-hr/mo, scale-to-zero) | Neon Pro or managed PostgreSQL with read replicas & PgBouncer |
| **Prescription AI** | Gemini Free Tier (`gemini-2.5-flash`) + local Tesseract OCR fallback | Gemini Tier 1+ paid quota with queueing worker (Celery/ARQ) |
| **Maps & Tiles** | OpenFreeMap style JSON (`dark`/`positron`/`liberty`) with caching | Self-hosted Protomaps / TileServer-GL (PMTiles on Cloudflare R2) |
| **Routing** | Self-hosted OSRM Docker (`osrm-backend` India OSM extract) + Haversine fallback when offline/unconfigured | Dedicated OSRM cluster or Valhalla multi-modal routing |
| **File Storage** | Local private filesystem (`./storage/private/`) behind auth proxy | S3 / Cloudflare R2 private bucket with pre-signed URLs |
| **Notifications** | In-app WebSocket notification feed + Expo Push Notifications | Expo Push + FCM/APNs + SMS OTP fallback |
| **Payments** | COD + Simulated payment endpoint + Razorpay/Stripe test webhook verifier | Live payment gateway with settlement payout automation |

---

## 5. Resilience, Offline & Mobile Strategy

- **Optimistic UI vs Truth**: Inventory, prescription approvals, and OTP delivery completion are never confirmed locally without backend confirmation.
- **Poor Network Handling**: TanStack Query caches read views (`medicines`, `orders`, `addresses`), displays stale-data indicators + skeleton loaders, and uses exponential backoff on transient failures.
- **Delivery GPS Resilience**: Delivery partner app buffers GPS pings locally when offline, transmits over WebSocket/REST batch when reconnected, and displays last-known coordinates + `last_location_at` timestamp on customer/admin screens so stale data is transparent rather than misleading.
