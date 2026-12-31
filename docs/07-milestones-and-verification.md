# MediBridge — Development Milestones, Dependencies & Verification Matrix

## 1. Milestone Dependency Graph

```mermaid
flowchart LR
    P1["Phase 1: Foundation\n(Monorepo, FastAPI, Neon/Alembic 0001,\nAuth & RBAC, Expo + Design System)"]
    P2["Phase 2: Catalogue & Shopping\n(Medicines, Search, Cart,\nAddresses, Checkout, Alembic 0002)"]
    P3["Phase 3: Prescriptions & AI\n(Private Upload, Gemini + Tesseract,\nPharmacist Review Workbench, Alembic 0003)"]
    P4["Phase 4: Hub Inventory\n(Batches, Expiry, FEFO Locks,\nMovements, Low-Stock Alerts, Alembic 0004)"]
    P5["Phase 5: Partner Pharmacies\n(Onboarding, Verification,\nPartner Stock, Sourcing, Alembic 0005)"]
    P6["Phase 6: Fulfilment Engine\n(Hub+Partner Split, Mixed Orders,\nAlternate Partner Re-route, Alembic 0006)"]
    P7["Phase 7: Delivery & Tracking\n(MapLibre/OSM, OSRM, WebSockets,\nBackground GPS, OTP POD, Alembic 0007)"]
    P8["Phase 8: Payments & Alerts\n(COD, Simulated, Webhook Verify,\nRefunds, Settlements, Reports, Alembic 0008)"]
    P9["Phase 9: Verification & Build\n(12 Mandatory Scenarios, RBAC Matrix,\nConcurrency, EAS Android Dev Build)"]

    P1 --> P2
    P1 --> P3
    P1 --> P4
    P1 --> P5
    P2 --> P6
    P3 --> P6
    P4 --> P6
    P5 --> P6
    P6 --> P7
    P6 --> P8
    P7 --> P9
    P8 --> P9
```

---

## 2. Phase Completion Matrix

| Phase | Scope Delivered | Key Verification Coverage |
|---|---|---|
| **Phase 1** | Monorepo, FastAPI modular skeleton, Neon PostgreSQL + Alembic `0001`, Argon2id + JWT + refresh session rotation + RBAC, Expo SDK 58 TS app, Dark/Light Design System, Role navigation, Auth + Profile/Address screens. | [test_security_and_config.py](../backend/tests/unit/test_security_and_config.py), [test_phase1_auth_rbac_customers.py](../backend/tests/integration/test_phase1_auth_rbac_customers.py) |
| **Phase 2** | Categories, Medicines, Ingredients, Images, Search/Filters/Suggestions, Cart decimal pricing, Customer Addresses, Order Checkout (`OTC` & `Rx` gate). | [test_phase2_catalogue_cart_orders.py](../backend/tests/integration/test_phase2_catalogue_cart_orders.py) |
| **Phase 3** | Private prescription upload, Gemini 2.5 Flash extraction + Pydantic nullable validation + PyMuPDF/Tesseract fallback, Catalogue matcher, Pharmacist review workbench (`APPROVED`/`REJECTED`/`CLARIFICATION_REQUIRED`), replacement upload. | [test_phase3_prescriptions.py](../backend/tests/integration/test_phase3_prescriptions.py) (incl. live Gemini check) |
| **Phase 4** | Medicine batches, Hub inventory CRUD, expiry & recall filtering, stock movements, low-stock & expiry alerts, FEFO `SELECT ... FOR UPDATE` reservation service. | [test_phase4_inventory_and_concurrency.py](../backend/tests/integration/test_phase4_inventory_and_concurrency.py) (incl. live Neon race test) |
| **Phase 5** | Partner registration, Admin verification/suspension, separate `partner_inventory`, sourcing request dispatch/accept/reject/ready/handover with authorized delivery guard. | [test_phase5_partners_and_procurement.py](../backend/tests/integration/test_phase5_partners_and_procurement.py) |
| **Phase 6** | Multi-source Fulfilment Engine: Hub-first + ranked Partner selection, mixed-source separate packages, missing-stock admin intervention flagging, alternate partner reassignment, parent rollup sync. | [test_phase6_fulfilment_engine.py](../backend/tests/integration/test_phase6_fulfilment_engine.py) |
| **Phase 7** | Delivery dispatch, direct Hub & Partner pickups, `DOORSTEP` & `MEET_AT_LOCATION`, MapLibre + OpenFreeMap + OSRM routing/fallback, authenticated WebSockets (`WS /api/v1/ws`), throttled GPS breadcrumbs, backend-verified OTP POD (`max_attempts=5`). | [test_phase7_deliveries_tracking_pod.py](../backend/tests/integration/test_phase7_deliveries_tracking_pod.py) |
| **Phase 8** | COD collection, Simulated payment, HMAC webhook validation & `external_event_id` idempotency, Refund & Partner Settlement ledgers, Admin operational reports, scoped in-app Notifications. | [test_phase8_payments_refunds_settlements_reports.py](../backend/tests/integration/test_phase8_payments_refunds_settlements_reports.py) |
| **Phase 9** | Cross-role RBAC permission matrix, client secret-hygiene audit, background GPS task definition, EAS Android dev build config (`eas.json`), self-hosted OSRM Compose template, lint/typecheck/Metro verification. | [test_phase9_rbac_permission_matrix.py](../backend/tests/integration/test_phase9_rbac_permission_matrix.py) |

---

## 3. Mapping of Mandatory Testing Scenarios (Section 20)

1. **Normal order fulfilled entirely by hub** → `test_hub_only_and_mixed_source_split_and_parent_completion_sync` ([test_phase6_fulfilment_engine.py](../backend/tests/integration/test_phase6_fulfilment_engine.py))
2. **Hub out of stock; partner fulfils directly** → `test_partner_inventory_sourcing_reject_reserves_zero_and_handover_guard` ([test_phase5_partners_and_procurement.py](../backend/tests/integration/test_phase5_partners_and_procurement.py)) & `test_mixed_source_dual_delivery_gps_stale_otp_lock_and_parent_sync` ([test_phase7_deliveries_tracking_pod.py](../backend/tests/integration/test_phase7_deliveries_tracking_pod.py))
3. **Mixed-source order creates separate packages** → `test_hub_only_and_mixed_source_split_and_parent_completion_sync` ([test_phase6_fulfilment_engine.py](../backend/tests/integration/test_phase6_fulfilment_engine.py)) & `test_mixed_source_dual_delivery_gps_stale_otp_lock_and_parent_sync` ([test_phase7_deliveries_tracking_pod.py](../backend/tests/integration/test_phase7_deliveries_tracking_pod.py))
4. **Partner rejects request; stock is not reserved** → `test_partner_inventory_sourcing_reject_reserves_zero_and_handover_guard` & `test_partner_rejection_reassignment_intervention_and_cancel_cleanup`
5. **Another partner can be selected** → `test_partner_rejection_reassignment_intervention_and_cancel_cleanup` ([test_phase6_fulfilment_engine.py](../backend/tests/integration/test_phase6_fulfilment_engine.py))
6. **Two customers compete for the final stock; only one succeeds** → `test_concurrent_checkout_for_final_stock_on_live_postgresql` ([test_phase4_inventory_and_concurrency.py](../backend/tests/integration/test_phase4_inventory_and_concurrency.py))
7. **Unreadable prescription requests clarification** → `test_unreadable_clarification_replacement_and_pharmacist_approval_sync` ([test_phase3_prescriptions.py](../backend/tests/integration/test_phase3_prescriptions.py))
8. **AI does not invent missing prescription information** → `test_ai_does_not_invent_missing_prescription_information` ([test_phase3_prescriptions.py](../backend/tests/integration/test_phase3_prescriptions.py))
9. **GPS failure shows last known location** → `test_mixed_source_dual_delivery_gps_stale_otp_lock_and_parent_sync` ([test_phase7_deliveries_tracking_pod.py](../backend/tests/integration/test_phase7_deliveries_tracking_pod.py))
10. **Invalid OTP does not complete delivery** → `test_mixed_source_dual_delivery_gps_stale_otp_lock_and_parent_sync` ([test_phase7_deliveries_tracking_pod.py](../backend/tests/integration/test_phase7_deliveries_tracking_pod.py))
11. **Parent order completes only after all packages are resolved** → `test_hub_only_and_mixed_source_split_and_parent_completion_sync` & `test_mixed_source_dual_delivery_gps_stale_otp_lock_and_parent_sync`
12. **Duplicate payment webhook does not duplicate a payment** → `test_webhook_idempotency_refunds_partner_settlements_reports_and_notifications` ([test_phase8_payments_refunds_settlements_reports.py](../backend/tests/integration/test_phase8_payments_refunds_settlements_reports.py))
