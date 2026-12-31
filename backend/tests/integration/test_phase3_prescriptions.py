"""Integration and AI safety tests for Phase 3 prescription processing."""

from io import BytesIO
from pathlib import Path

import pymupdf
from httpx import AsyncClient
from PIL import Image, ImageDraw
import pytest

from app.core.config import get_settings
from app.modules.prescriptions.extractor import (
    ExtractionRunResult,
    PrescriptionExtractor,
    _parse_ocr_text_conservatively,
)
from app.modules.prescriptions.schemas import (
    AIExtractedMedicineItem,
    AIExtractionSchema,
)


def _make_sample_pdf_bytes(lines: list[str]) -> bytes:
    doc = pymupdf.open()
    page = doc.new_page()
    y = 72
    for line in lines:
        page.insert_text((72, y), line, fontsize=12)
        y += 22
    return doc.tobytes()


def _make_sample_png_bytes(lines: list[str]) -> bytes:
    img = Image.new("RGB", (900, 500), color="white")
    draw = ImageDraw.Draw(img)
    y = 40
    for line in lines:
        draw.text((40, y), line, fill="black")
        y += 42
    buf = BytesIO()
    img.save(buf, format="PNG")
    return buf.getvalue()


async def _login_admin(client: AsyncClient, creds: dict[str, str]) -> dict[str, str]:
    resp = await client.post(
        "/api/v1/auth/login",
        json={"identifier": creds["email"], "password": creds["password"]},
    )
    assert resp.status_code == 200
    return {"Authorization": f"Bearer {resp.json()['access_token']}"}


async def _register_customer_with_address(
    client: AsyncClient, *, email: str, phone: str
) -> tuple[dict[str, str], str]:
    reg = await client.post(
        "/api/v1/auth/register",
        json={
            "email": email,
            "phone": phone,
            "full_name": "Rx Customer",
            "password": "CustomerPass123",
            "role": "CUSTOMER",
        },
    )
    assert reg.status_code == 201
    hdr = {"Authorization": f"Bearer {reg.json()['access_token']}"}
    addr = await client.post(
        "/api/v1/customers/me/addresses",
        headers=hdr,
        json={
            "label": "Home",
            "recipient_name": "Rx Customer",
            "recipient_phone": phone,
            "address_line1": "22 Residency Rd",
            "city": "Bengaluru",
            "state": "Karnataka",
            "postal_code": "560001",
        },
    )
    return hdr, addr.json()["id"]


async def _seed_rx_catalogue(client: AsyncClient, admin_hdr: dict[str, str]) -> dict[str, str]:
    cat = (
        await client.post(
            "/api/v1/admin/categories",
            headers=admin_hdr,
            json={"name": "Antibiotics", "slug": "antibiotics"},
        )
    ).json()
    amox = (
        await client.post(
            "/api/v1/admin/medicines",
            headers=admin_hdr,
            json={
                "category_id": cat["id"],
                "sku": "RX-AMOX-500",
                "brand_name": "Mox 500",
                "generic_name": "Amoxicillin",
                "strength": "500 mg",
                "dosage_form": "CAPSULE",
                "pack_size": "Strip of 10 capsules",
                "manufacturer": "Sun Pharma",
                "mrp": "135.00",
                "selling_price": "120.00",
                "rx_required": True,
                "schedule_class": "H",
                "ingredients": [
                    {"ingredient_name": "Amoxicillin", "strength_value": "500 mg"}
                ],
            },
        )
    ).json()
    return {"amox_id": amox["id"]}


async def test_ai_does_not_invent_missing_prescription_information() -> None:
    """Mandatory Scenario 8: missing strength/frequency/duration/quantity remain None."""
    ocr_text = "Tab Paracetamol\nCap Amoxicillin 500 mg"
    parsed = _parse_ocr_text_conservatively(
        ocr_text, warning_note="Test conservative extraction"
    )
    assert parsed.doctor_name is None
    assert parsed.doctor_registration_no is None
    assert parsed.prescribed_date is None
    assert len(parsed.items) == 2

    first = parsed.items[0]
    assert first.medicine_name == "Paracetamol"
    assert first.strength is None
    assert first.dosage is None
    assert first.frequency is None
    assert first.duration is None
    assert first.quantity is None

    second = parsed.items[1]
    assert second.medicine_name == "Amoxicillin"
    assert second.strength == "500 mg"
    assert second.quantity is None


async def test_private_upload_validation_and_file_access_control(
    client: AsyncClient,
    seeded_admin_credentials: dict[str, str],
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("PRIVATE_STORAGE_DIR", str(tmp_path / "priv"))
    get_settings.cache_clear()

    admin_hdr = await _login_admin(client, seeded_admin_credentials)
    cust1_hdr, _ = await _register_customer_with_address(
        client, email="rx1@medibridge.app", phone="+919822222201"
    )
    cust2_hdr, _ = await _register_customer_with_address(
        client, email="rx2@medibridge.app", phone="+919822222202"
    )

    # Spoofed non-image/non-pdf rejected with 415
    bad = await client.post(
        "/api/v1/prescriptions/upload",
        headers=cust1_hdr,
        files={"file": ("evil.png", b"not-a-real-png-binary", "image/png")},
    )
    assert bad.status_code == 415

    # Valid PDF upload succeeds and enforces owner/pharmacist file access
    pdf_bytes = _make_sample_pdf_bytes(
        ["Rx", "Cap Amoxicillin 500 mg BD x 5 days"]
    )
    # Disable live external call in deterministic unit/integration test by clearing key
    monkeypatch.setenv("GEMINI_API_KEY", "")
    get_settings.cache_clear()

    up = await client.post(
        "/api/v1/prescriptions/upload",
        headers=cust1_hdr,
        files={"file": ("rx.pdf", pdf_bytes, "application/pdf")},
    )
    assert up.status_code == 201, up.text
    rx = up.json()
    assert rx["status"] == "NEEDS_REVIEW"
    assert rx["latest_extraction"]["engine"] == "PYMUPDF"

    # Owner & Admin can download private file; Customer 2 gets 403
    assert (
        await client.get(f"/api/v1/prescriptions/{rx['id']}/file", headers=cust1_hdr)
    ).status_code == 200
    assert (
        await client.get(f"/api/v1/prescriptions/{rx['id']}/file", headers=admin_hdr)
    ).status_code == 200
    assert (
        await client.get(f"/api/v1/prescriptions/{rx['id']}/file", headers=cust2_hdr)
    ).status_code == 403
    get_settings.cache_clear()


async def test_unreadable_clarification_replacement_and_pharmacist_approval_sync(
    client: AsyncClient,
    seeded_admin_credentials: dict[str, str],
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Mandatory Scenario 7: unreadable Rx -> clarification -> replacement -> pharmacist approval."""
    monkeypatch.setenv("PRIVATE_STORAGE_DIR", str(tmp_path / "priv"))
    monkeypatch.setenv("GEMINI_API_KEY", "")
    get_settings.cache_clear()

    admin_hdr = await _login_admin(client, seeded_admin_credentials)
    seeded = await _seed_rx_catalogue(client, admin_hdr)
    cust_hdr, addr_id = await _register_customer_with_address(
        client, email="clarify@medibridge.app", phone="+919822222203"
    )

    # 1. Customer uploads blurry/blank PDF (unreadable)
    blank_pdf = _make_sample_pdf_bytes([])
    up1 = await client.post(
        "/api/v1/prescriptions/upload",
        headers=cust_hdr,
        files={"file": ("blurry.pdf", blank_pdf, "application/pdf")},
    )
    assert up1.status_code == 201
    rx1 = up1.json()
    assert rx1["status"] == "NEEDS_REVIEW"
    assert len(rx1["items"]) == 0
    assert rx1["latest_extraction"]["warnings"]

    # 2. Customer checks out Rx medicine linked to rx1 -> Order stays AWAITING_PHARMACIST
    await client.post(
        "/api/v1/cart/items",
        headers=cust_hdr,
        json={"medicine_id": seeded["amox_id"], "quantity": 1},
    )
    order = (
        await client.post(
            "/api/v1/orders/checkout",
            headers=cust_hdr,
            json={
                "delivery_address_id": addr_id,
                "prescription_id": rx1["id"],
                "payment_method": "COD",
            },
        )
    ).json()
    assert order["status"] == "AWAITING_PHARMACIST"

    # 3. Customer cannot review their own prescription (403)
    assert (
        await client.post(
            f"/api/v1/admin/prescriptions/{rx1['id']}/review",
            headers=cust_hdr,
            json={"decision": "APPROVED", "remarks": "Self approve attempt"},
        )
    ).status_code == 403

    # 4. Pharmacist requests clarification (AI never auto-approves)
    clarify = await client.post(
        f"/api/v1/admin/prescriptions/{rx1['id']}/review",
        headers=admin_hdr,
        json={
            "decision": "CLARIFICATION_REQUIRED",
            "remarks": "Prescription scan is blank/illegible. Please upload a clearer photo.",
        },
    )
    assert clarify.status_code == 200
    assert clarify.json()["status"] == "CLARIFICATION_REQUIRED"

    # 5. Customer replaces with legible Rx containing Amoxicillin 500 mg + an unmatched drug
    clear_pdf = _make_sample_pdf_bytes(
        [
            "Cap Amoxicillin 500 mg BD x 5 days",
            "Tab UnknownExperimental 250 mg OD",
        ]
    )
    rep = await client.post(
        f"/api/v1/prescriptions/{rx1['id']}/replace",
        headers=cust_hdr,
        files={"file": ("clear_rx.pdf", clear_pdf, "application/pdf")},
    )
    assert rep.status_code == 201, rep.text
    rx2 = rep.json()
    assert rx2["replaced_from_prescription_id"] == rx1["id"]
    assert rx2["status"] == "NEEDS_REVIEW"
    assert len(rx2["items"]) == 2
    assert rx2["unmatched_count"] == 1
    amox_item = next(
        i for i in rx2["items"] if i["matched_medicine_id"] == seeded["amox_id"]
    )
    assert amox_item["matched_medicine"]["brand_name"] == "Mox 500"

    # Linked order automatically points to replacement rx2
    order_after_rep = (
        await client.get(f"/api/v1/orders/{order['id']}", headers=cust_hdr)
    ).json()
    assert order_after_rep["prescription_id"] == rx2["id"]
    assert order_after_rep["status"] == "AWAITING_PHARMACIST"

    # 6. Pharmacist corrects quantity & approves rx2 -> linked order transitions to APPROVED!
    approve = await client.post(
        f"/api/v1/admin/prescriptions/{rx2['id']}/review",
        headers=admin_hdr,
        json={
            "decision": "APPROVED",
            "remarks": "Verified Amoxicillin 500 mg BD x 5 days (10 caps).",
            "item_corrections": [
                {
                    "item_id": amox_item["id"],
                    "pharmacist_medicine_id": seeded["amox_id"],
                    "pharmacist_corrected_quantity": 10,
                    "is_confirmed_by_pharmacist": True,
                }
            ],
        },
    )
    assert approve.status_code == 200
    assert approve.json()["status"] == "APPROVED"

    final_order = (
        await client.get(f"/api/v1/orders/{order['id']}", headers=cust_hdr)
    ).json()
    assert final_order["status"] == "APPROVED"
    get_settings.cache_clear()


async def test_gemini_structured_extractor_live_on_synthetic_image() -> None:
    """Smoke-test real Gemini multimodal extraction if GEMINI_API_KEY is configured."""
    get_settings.cache_clear()
    settings = get_settings()
    if not settings.gemini_api_key.strip():
        pytest.skip("GEMINI_API_KEY not configured")

    png_bytes = _make_sample_png_bytes(
        [
            "Dr. Mehta Clinic - Reg No KMC-4521",
            "Rx",
            "1. Paracetamol 500 mg - 1 tab BD x 3 days",
            "2. Amoxicillin 500 mg",
        ]
    )
    result: ExtractionRunResult = PrescriptionExtractor().extract(
        file_bytes=png_bytes, mime_type="image/png"
    )
    assert result.engine == "GEMINI"
    assert len(result.parsed.items) >= 2
    # Item 2 ("Amoxicillin 500 mg") has no quantity or duration written -> must stay None
    amox = next(
        (i for i in result.parsed.items if i.medicine_name and "amox" in i.medicine_name.lower()),
        None,
    )
    assert amox is not None
    assert amox.quantity is None
    assert amox.duration is None
