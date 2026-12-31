# MediBridge

AI-assisted multi-pharmacy medicine ordering, inventory, multi-source fulfilment, and live delivery tracking ecosystem (₹0 free-first open-source stack).

## Stack Overview

- **Mobile Application (`mobile/`)**: Expo SDK 58 + React Native + TypeScript, Expo Router, Zustand, TanStack Query, React Hook Form + Zod, `@maplibre/maplibre-react-native` (Android Dev Build) + interactive OpenStreetMap tile/GeoJSON fallback (Expo Go), `expo-location` & `expo-task-manager`, `expo-camera` / `expo-document-picker` / `expo-image-picker`.
- **Backend API (`backend/`)**: Modular monolithic Python 3.11 + FastAPI + Uvicorn, SQLAlchemy 2.0 Async, Alembic migrations (`0001`–`0009`), Pydantic v2, Argon2id + JWT + HMAC-SHA256 POD OTP & Webhook verification, FastAPI WebSockets (`/api/v1/ws`).
- **Database**: Neon PostgreSQL (serverless Postgres over asyncpg SSL + PgBouncer pooler compatibility).
- **AI Prescription Extraction**: Google Gemini (`gemini-2.5-flash`) with strict non-hallucinating nullable schema + PyMuPDF/Tesseract OCR fallback, strictly gated behind pharmacist clinical sign-off.
- **Mapping & Routing**: OpenFreeMap / OpenStreetMap tiles + GeoJSON overlays + self-hostable OSRM Docker service (`docker-compose.osrm.yml`) with deterministic road-factor fallback.

---

## Deploy Backend to Render (Free Tier) + Run Mobile Anywhere

Deploy only the FastAPI backend once on Render (backed by Neon PostgreSQL), then run just the Expo frontend on any laptop without installing Python or PostgreSQL locally.

1. In Render Dashboard, choose **New → Blueprint** and connect `Hemanth40/MEDIBRIDGE` (uses [render.yaml](render.yaml)).
2. Paste your two required secret environment variables when prompted:
   - `DATABASE_URL` (your Neon PostgreSQL connection string)
   - `GEMINI_API_KEY` (your Gemini API key)
   *(Render auto-generates `JWT_SECRET_KEY`, `OTP_HMAC_SECRET`, and `PAYMENT_WEBHOOK_SECRET`, runs `alembic upgrade head`, ensures roles via `seed_phase1.py`, and serves on `$PORT`.)*
3. Once live (e.g. `https://medibridge-api.onrender.com`), verify `https://<your-service>.onrender.com/health` returns `{"status":"ok","service":"medibridge-api"}`.
4. **On the other laptop** (mobile only):
   ```powershell
   git clone https://github.com/Hemanth40/MEDIBRIDGE.git
   cd MEDIBRIDGE\mobile
   npm install
   ```
   Create `mobile/.env` from [mobile/.env.example](mobile/.env.example) pointing to your Render URL:
   ```env
   EXPO_PUBLIC_API_URL=https://<your-service>.onrender.com/api/v1
   ```
   Then start Expo (`npx expo start`) and scan the QR code in Expo Go.

> **Free-Tier Notes:** Render Free instances sleep after 15 minutes of inactivity (first request takes ~30–50s to wake) and use ephemeral disk storage, so files uploaded locally to `backend/storage/private/` do not persist across container restarts unless persistent storage is added. PostgreSQL data in Neon always persists.

---

## Setting Up Locally on Another Laptop

> **Important:** `backend/.env`, `mobile/.env`, and local files in `backend/storage/private/` are excluded from Git for security. Create `.env` files on the new laptop before running.

### 1. Backend Setup (FastAPI + Neon PostgreSQL)

1. Copy [backend/.env.example](backend/.env.example) to `backend/.env` and configure:
   - `DATABASE_URL` (your Neon PostgreSQL connection string or local PostgreSQL URL)
   - `GEMINI_API_KEY` (server-side Gemini API key)
   - Strong random values for `JWT_SECRET_KEY`, `OTP_HMAC_SECRET`, `PAYMENT_WEBHOOK_SECRET`
   - Optional `BOOTSTRAP_ADMIN_*` variables if bootstrapping a fresh database
2. Create a Python virtual environment & install dependencies:
   - **Windows (PowerShell)**:
     ```powershell
     cd backend
     python -m venv .venv
     .\.venv\Scripts\python.exe -m pip install -r requirements.txt
     ```
   - **macOS / Linux**:
     ```bash
     cd backend
     python3 -m venv .venv
     .venv/bin/python -m pip install -r requirements.txt
     ```
3. Run Alembic migrations (`0001` → `0009`) on a fresh database (skip if pointing to an already-migrated Neon database at head):
   ```powershell
   .\.venv\Scripts\alembic.exe upgrade head
   ```
4. Seed canonical roles (and optional Admin account if `BOOTSTRAP_ADMIN_*` env vars are set):
   ```powershell
   .\.venv\Scripts\python.exe scripts\seed_phase1.py
   ```
   Optional synthetic sample data scripts (`seed_phase2_catalogue.py`, `seed_phase4_hub_inventory.py`, `seed_phase5_partners.py`, `seed_phase7_delivery.py`) can be run manually for demo/test data if needed.
5. Start the API server:
   ```powershell
   .\.venv\Scripts\python.exe -m uvicorn app.main:app --reload --host 0.0.0.0 --port 8000
   ```
6. Run backend tests:
   ```powershell
   .\.venv\Scripts\python.exe -m pytest -v
   ```

---

### 2. Mobile Setup (Expo Go / Dev Build)

1. Install Node dependencies:
   ```powershell
   cd mobile
   npm install
   ```
2. Copy [mobile/.env.example](mobile/.env.example) to `mobile/.env` and set `EXPO_PUBLIC_API_URL` for your setup:
   - **Physical device on same Wi-Fi (LAN)**: `http://<YOUR_HOST_LAN_IP>:8000/api/v1`
   - **Android Emulator**: `http://10.0.2.2:8000/api/v1`
   - **Expo Web on same machine**: `http://localhost:8000/api/v1`
3. Start Expo:
   ```powershell
   npx expo start
   ```
4. **Alternative — Windows ngrok Unified Gateway** (when phone and laptop are on different networks):
   - Requires `ngrok` installed and authenticated (`ngrok config add-authtoken <TOKEN>`).
   - Run [start-ngrok.ps1](start-ngrok.ps1) from the repo root:
     ```powershell
     .\start-ngrok.ps1
     ```
   - The script starts FastAPI (`:8000`), the proxy (`:8090`), and ngrok, automatically updates `mobile/.env` with your active tunnel URL, and prints the Expo Go link and QR code.
5. **Android Development Build** (optional, for native MapLibre vector tiles & Android background location service):
   - Configured in [mobile/eas.json](mobile/eas.json):
     ```powershell
     cd mobile
     npx expo prebuild --platform android
     npx expo run:android
     # or: eas build --profile development --platform android
     ```
6. **Optional Self-Hosted OSRM Routing**: See [docker-compose.osrm.yml](docker-compose.osrm.yml).

---

## Accounts & Roles

- **Shared Database**: When pointing `backend/.env` (`DATABASE_URL`) to your existing Neon database, existing Admin, Partner Pharmacy, Delivery Partner, and Customer accounts work immediately across laptops.
- **Fresh Database**: Set `BOOTSTRAP_ADMIN_EMAIL`, `BOOTSTRAP_ADMIN_PHONE`, and `BOOTSTRAP_ADMIN_PASSWORD` in `backend/.env` and run `scripts/seed_phase1.py` to create the Admin/Pharmacist account. Customers, Partner Pharmacies, and Delivery Partners can register directly from the app Sign Up screen (`/api/v1/auth/register`); new Partners and Riders require Admin approval before receiving orders or deliveries.

## Documentation Index

1. [System Architecture](docs/01-system-architecture.md)
2. [Database ERD & Schema](docs/02-database-architecture.md)
3. [Backend Modules & API Contracts](docs/03-backend-modules-and-api-contracts.md)
4. [State Machines & Workflows](docs/04-state-machines-and-workflows.md)
5. [Inventory, Fulfilment & Live Tracking](docs/05-inventory-fulfilment-and-tracking.md)
6. [Mobile Architecture & UI Design System](docs/06-mobile-architecture-and-ui-design-system.md)
7. [Development Milestones & Verification](docs/07-milestones-and-verification.md)
