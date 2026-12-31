# MediBridge — Expo Mobile Architecture & UI Design System

## 1. Navigation & Role Architecture (Expo Router)

```text
mobile/app/
├── _layout.tsx                    # Root Providers: SafeArea, ThemeProvider, QueryClient, AuthHydrator, Toast
├── index.tsx                      # Auth & Role Gate -> redirects to active role home or /(auth)/onboarding
├── (auth)/
│   ├── _layout.tsx
│   ├── onboarding.tsx             # Branded welcome visual + Get Started
│   ├── login.tsx                  # Email/phone + password login
│   ├── register.tsx               # Role registration (Customer / Partner Pharmacy / Delivery Partner)
│   └── forgot-password.tsx        # Request & complete password reset
├── (customer)/
│   ├── _layout.tsx                # 4-Tab Bar: Home, Orders, Cart (badge), Profile
│   ├── home.tsx                   # Delivery location header, search, quick actions, AI Rx banner, categories
│   ├── catalog.tsx                # Filterable medicine search (form, strength, category, Rx badge)
│   ├── medicine/[id].tsx          # Detail, ingredients, stock source badge, Add to Cart
│   ├── prescription-upload.tsx    # Camera scanner + gallery/PDF picker + upload progress
│   ├── cart.tsx                   # Line items, steppers, Rx status check, Proceed to Checkout
│   ├── checkout.tsx               # Address book / Meet-at-location pin, Rx link, Payment method
│   ├── orders.tsx                 # Active & past orders list
│   ├── order/[id].tsx             # Parent order, package splits, live MapLibre tracking, OTP POD display
│   ├── profile.tsx                # Profile details, theme toggle, logout
│   └── addresses.tsx              # Multi-address CRUD & map coordinate picker
├── (admin)/
│   ├── _layout.tsx                # 4-Tab Bar: Dashboard, Orders, Inventory, Partners
│   ├── dashboard.tsx              # Live KPIs, Rx queue preview, Hub low-stock & expiring alerts
│   ├── prescriptions/
│   │   ├── index.tsx              # Pending Rx verification queue
│   │   └── [id].tsx               # Split prescription image/PDF + editable AI extraction + Approve/Reject/Clarify
│   ├── orders/
│   │   ├── index.tsx              # Operational order queue
│   │   └── [id].tsx               # Allocation planner (Hub vs Partner selection) + package dispatch + driver assign
│   ├── inventory/
│   │   ├── index.tsx              # Hub stock, batch expiry badges, stock-in / adjust actions
│   │   └── catalogue.tsx          # Add/edit medicines & ingredients
│   ├── partners/
│   │   ├── index.tsx              # Partner onboarding verification, active/suspended partners
│   │   └── reports.tsx            # Operational reports & settlement overview
├── (partner)/
│   ├── _layout.tsx                # 4-Tab Bar: Home, Inventory, Requests, History
│   ├── home.tsx                   # Pharmacy operational status (OPEN/CLOSED), KPIs, pending request alerts
│   ├── requests.tsx               # Incoming sourcing requests (Accept/Reject, qty/price confirm, ready, handover)
│   ├── inventory.tsx              # Partner medicines, batch expiry, price, availability toggles
│   └── history.tsx                # Completed handovers & settlements
└── (delivery)/
    ├── _layout.tsx                # 4-Tab Bar: Home (Map), Assignments, History, Profile
    ├── home.tsx                   # Map-first live route view, availability toggle, active task sheet
    ├── assignment/[id].tsx        # Pickup details (Hub vs Partner), route nav, arrival, OTP POD entry
    ├── history.tsx                # Completed deliveries & earnings
    └── profile.tsx                # Vehicle, license status, theme, logout
```

### Role Gate & Multi-Role Support
- JWT claims + `/auth/me` return the user's assigned roles (`roles[]`) and `activeRole` stored in Zustand + SecureStore.
- Attempting to navigate to another role's route group redirects to the authorized role root; all authorization is strictly mirrored by FastAPI RBAC dependencies.

---

## 2. UI Design System ("Clinical Midnight Glass")

MediBridge uses an intentional, clinical-grade dark-first glassmorphism system paired with a crisp daylight light theme. Design choices avoid noisy SaaS templates: glass panels sit over quiet atmospheric backgrounds with sharp `1px` borders and high-contrast readable typography for dosages, warnings, and operational queues.

### 2.1 Color Tokens

| Token | Dark Theme (Primary) | Light Theme | Usage |
|---|---|---|---|
| `bgCanvas` | `#061311` | `#F3F8F6` | Root screen canvas |
| `bgAtmosphere` | `#0B231E` | `#E4F1EC` | Subtle top-left radial emerald mist |
| `surfaceGlass` | `rgba(14, 34, 30, 0.72)` | `rgba(255, 255, 255, 0.86)` | Primary cards, sheets, tab bar |
| `surfaceElevated` | `rgba(20, 48, 42, 0.85)` | `#FFFFFF` | Modals, active inputs, interactive tiles |
| `borderSubtle` | `rgba(167, 243, 208, 0.14)` | `rgba(15, 76, 58, 0.12)` | Hairline `1px` card & input borders |
| `borderStrong` | `rgba(24, 199, 127, 0.40)` | `rgba(16, 185, 129, 0.45)` | Active/focused field or selected pill |
| `accentPrimary` | `#16C784` | `#0E9F6E` | Primary CTA buttons, route lines, active tabs |
| `accentPrimaryText` | `#042117` | `#FFFFFF` | High-contrast text on primary emerald CTA |
| `accentSoft` | `rgba(22, 199, 132, 0.16)` | `rgba(14, 159, 110, 0.12)` | Soft badges, icon plates, pills |
| `textPrimary` | `#F1F7F5` | `#0B1F19` | Headings, medicine names, totals |
| `textSecondary` | `#9DB8AF` | `#47645B` | Subtitles, strengths, metadata |
| `textMuted` | `#6A867D` | `#748F86` | Placeholders, timestamps |
| `statusSuccess` | `#22C55E` | `#15803D` | Verified Rx, In Stock, Delivered |
| `statusWarning` | `#F59E0B` | `#B45309` | Pending Review, Expiring Soon, Stale GPS |
| `statusDanger` | `#EF4444` | `#DC2626` | Out of Stock, Rejected, Critical Alert |
| `statusInfo` | `#38BDF8` | `#0284C7` | Partner Sourced, In Transit |

### 2.2 Typography, Spacing & Radius
- **Font Family**: System geometric sans (`Inter` / `Plus Jakarta Sans` loaded via `@expo-google-fonts` with crisp native fallback; `JetBrains Mono` / tabular-nums for order codes `#MB10245`, OTPs, prices `₹196.00`, and batch numbers).
- **Scale**: `display 28/34 Bold`, `h1 22/28 Bold`, `h2 18/24 SemiBold`, `title 16/22 SemiBold`, `body 14/20 Regular`, `caption 12/16 Medium`, `micro 11/14 SemiBold`. Minimum touch-label contrast >= 4.5:1; minimum interactive target `44×44 dp`.
- **Spacing**: `4, 8, 12, 16, 20, 24, 32` px scale; screen horizontal gutter `16px`.
- **Radii**: `sm 10`, `md 14`, `lg 18`, `xl 24`, `pill 999` (used deliberately—no bubbly pill overload on dense data rows).

---

## 3. Representative Screen Specifications (Per Role)

1. **Customer — Home & Discovery**:
   - Top bar: delivery address dropdown (`Deliver to Bengaluru, 560001`), notification bell with unread dot.
   - Personalized greeting + full-width glass search input (`Search medicines, brands, generics...`).
   - 4-column quick-action row: `Upload Rx`, `Order Again`, `Nearby Care`, `Offers`.
   - Highlighted AI Prescription Card (`AI Powered · Upload Prescription`, clear copy: *Verified by Gemini AI & licensed pharmacist*).
   - Category pills + medicine cards showing product visual, generic/brand, strength/pack, `₹` price, and unambiguous `Rx Required` vs `OTC` badge.
2. **Customer — Upload Prescription**:
   - Full-bleed live camera viewfinder with subtle corner brackets + emerald scan guide, bottom bar with Gallery picker, PDF document picker, Capture button, and Flash toggle; followed by preview + upload progress bar.
3. **Customer — Multi-Package Order Tracking**:
   - Package tabs when order splits (`Package 1 · Central Hub`, `Package 2 · Sri Ganesh Medicals`).
   - 4-milestone horizontal progress stepper, live MapLibre dark/light map with emerald route polyline + courier/destination pins, delivery partner card (name, vehicle, phone/status, GPS freshness timestamp), and customer OTP display card when `ARRIVED_AT_CUSTOMER` / `AWAITING_POD`.
4. **Admin / Pharmacist — Dashboard & Prescription Workbench**:
   - Operational KPI strip (`Orders`, `Pending Rx`, `Low Stock`, `Expiring`), high-priority `Prescription Review` queue with thumbnail + extracted count + `Review` CTA (AI never auto-approves), and `Hub Inventory` table with batch/expiry indicators.
   - Workbench screen splits scrollable zoomable prescription image/PDF (top) with extracted medicine cards (bottom) where pharmacist can edit name/strength/quantity, bind catalogue medicine, inspect extraction warnings, and submit `Approve`, `Reject`, or `Request Clarification` with mandatory clinical remarks.
5. **Partner Pharmacy — Sourcing Requests**:
   - Pharmacy header with `OPEN/CLOSED` toggle + daily KPIs (`Requests`, `Accepted`, `Today ₹`).
   - Structured request cards (`PR-7841`, items, requested qty, SLA countdown) with inline `Accept & Confirm` / `Reject` modals, followed by `Preparing` -> `Ready for Pickup` -> `Confirm Handover` (blocked until driver assignment exists).
6. **Delivery Partner — Map-First Assignment**:
   - Full-screen MapLibre canvas showing pickup (`Central Hub` or `Partner Shop`) -> customer (`Doorstep` or `Meet Pin`), floating ETA/distance chip (`1.8 km · 6 min`), bottom glass sheet with source address, handover instructions, `Start Navigation`, stage action slider/button, and 6-digit OTP verification pad.
