"""AI prescription extraction via Gemini multimodal API with open-source OCR fallback."""

from dataclasses import dataclass
from io import BytesIO
import logging
import re
import time
from typing import Any

import pymupdf
from google import genai
from google.genai import types
from PIL import Image
import pytesseract

from app.core.config import get_settings
from app.modules.prescriptions.schemas import (
    AIExtractedMedicineItem,
    AIExtractionSchema,
)

logger = logging.getLogger("medibridge.prescriptions")

ANTI_HALLUCINATION_SYSTEM_PROMPT = """You are a clinical document transcription assistant for MediBridge.
Extract ONLY information that is clearly legible in the uploaded prescription image or PDF.

CRITICAL SAFETY RULES:
1. NEVER invent, guess, or autocomplete missing medicine names, strengths, dosage forms, dosages, frequencies, durations, quantities, patient names, or doctor information.
2. If any field is illegible, blurry, cut off, or not written on the prescription, set that field to null.
3. Add a clear human-readable warning in `warnings` for any blurred handwriting, ambiguous strength/unit, missing doctor signature/date, or unreadable section.
4. Set `is_readable = false` if the image/document is blank, unrelated, or too blurry to safely transcribe medicines.
5. Do NOT convert brands to generics or make clinical recommendations; transcribe strictly what is visible.
"""

DOSAGE_FORM_KEYWORDS = {
    "tab": "TABLET",
    "tablet": "TABLET",
    "tablets": "TABLET",
    "cap": "CAPSULE",
    "capsule": "CAPSULE",
    "capsules": "CAPSULE",
    "syp": "SYRUP",
    "syrup": "SYRUP",
    "inj": "INJECTION",
    "sachet": "POWDER",
}
STRENGTH_PATTERN = re.compile(r"\b(\d+(?:\.\d+)?\s*(?:mg|mcg|g|ml|iu|%))\b", re.IGNORECASE)
FREQ_PATTERN = re.compile(
    r"\b(OD|BD|TDS|QID|HS|SOS|1-0-1|1-1-1|0-0-1|1-0-0|once daily|twice daily|thrice daily)\b",
    re.IGNORECASE,
)
DURATION_PATTERN = re.compile(r"\b(\d+\s*(?:day|days|week|weeks|month|months))\b", re.IGNORECASE)
QTY_PATTERN = re.compile(r"\b(?:qty|quantity|#)\s*[:\-]?\s*(\d+)\b", re.IGNORECASE)


@dataclass(frozen=True, slots=True)
class ExtractionRunResult:
    engine: str
    model_name: str | None
    parsed: AIExtractionSchema
    raw_payload: dict[str, Any]


def _parse_ocr_text_conservatively(text: str, *, warning_note: str) -> AIExtractionSchema:
    """Parse plain OCR text without inventing any missing fields."""
    lines = [ln.strip() for ln in text.splitlines() if ln.strip()]
    items: list[AIExtractedMedicineItem] = []

    for line in lines:
        lower = line.lower()
        if any(skip in lower for skip in ("dr.", "clinic", "hospital", "date", "patient", "rx")):
            # Only treat lines starting with Rx or containing medicine clues if they have strength/form
            if not STRENGTH_PATTERN.search(line) and not any(k in lower for k in DOSAGE_FORM_KEYWORDS):
                continue

        strength_match = STRENGTH_PATTERN.search(line)
        freq_match = FREQ_PATTERN.search(line)
        dur_match = DURATION_PATTERN.search(line)
        qty_match = QTY_PATTERN.search(line)

        detected_form: str | None = None
        for token, canonical in DOSAGE_FORM_KEYWORDS.items():
            if re.search(rf"\b{re.escape(token)}\b", lower):
                detected_form = canonical
                break

        if strength_match or detected_form or lower.startswith(("rx ", "tab.", "cap.")):
            cleaned_name = line
            for pattern in (STRENGTH_PATTERN, FREQ_PATTERN, DURATION_PATTERN, QTY_PATTERN):
                cleaned_name = pattern.sub("", cleaned_name)
            cleaned_name = re.sub(
                r"\b(rx|tab\.?|tablet|tablets|cap\.?|capsule|capsules|syp\.?|syrup)\b",
                "",
                cleaned_name,
                flags=re.IGNORECASE,
            )
            cleaned_name = re.sub(r"[\-\|:]+", " ", cleaned_name).strip(" .,;:-")
            items.append(
                AIExtractedMedicineItem(
                    raw_line=line,
                    medicine_name=cleaned_name or None,
                    strength=strength_match.group(1) if strength_match else None,
                    dosage_form=detected_form,
                    dosage=None,
                    frequency=freq_match.group(1) if freq_match else None,
                    duration=dur_match.group(1) if dur_match else None,
                    quantity=int(qty_match.group(1)) if qty_match else None,
                    confidence=0.45,
                )
            )

    warnings = [warning_note]
    is_readable = len(items) > 0
    if not items:
        warnings.append(
            "No legible medicine lines could be parsed automatically. Pharmacist review or clearer upload required."
        )

    return AIExtractionSchema(
        overall_confidence=0.45 if items else 0.1,
        is_readable=is_readable,
        warnings=warnings,
        items=items,
    )


class PrescriptionExtractor:
    """Runs Gemini multimodal extraction with free open-source fallback."""

    def extract(self, *, file_bytes: bytes, mime_type: str) -> ExtractionRunResult:
        settings = get_settings()
        api_key = settings.gemini_api_key.strip()
        gemini_err: str | None = None

        if api_key:
            client = genai.Client(api_key=api_key)
            for attempt in range(2):
                try:
                    response = client.models.generate_content(
                        model=settings.gemini_model,
                        contents=[
                            ANTI_HALLUCINATION_SYSTEM_PROMPT,
                            types.Part.from_bytes(data=file_bytes, mime_type=mime_type),
                        ],
                        config=types.GenerateContentConfig(
                            response_mime_type="application/json",
                            response_schema=AIExtractionSchema,
                            temperature=0.0,
                        ),
                    )
                    parsed = AIExtractionSchema.model_validate_json(response.text)
                    return ExtractionRunResult(
                        engine="GEMINI",
                        model_name=settings.gemini_model,
                        parsed=parsed,
                        raw_payload=parsed.model_dump(mode="json"),
                    )
                except Exception as exc:  # noqa: BLE001
                    gemini_err = f"{type(exc).__name__}: {str(exc)[:220]}"
                    is_transient = any(
                        tok in gemini_err for tok in ("503", "429", "UNAVAILABLE", "RESOURCE_EXHAUSTED")
                    )
                    if is_transient and attempt == 0:
                        logger.info("Transient Gemini error (%s); retrying once...", gemini_err[:80])
                        time.sleep(1.5)
                        continue
                    logger.warning(
                        "Gemini prescription extraction failed; falling back to OCR: %s",
                        gemini_err,
                    )
                    break

        return self._extract_with_open_source_fallback(
            file_bytes=file_bytes,
            mime_type=mime_type,
            gemini_error=gemini_err,
        )

    def _extract_with_open_source_fallback(
        self,
        *,
        file_bytes: bytes,
        mime_type: str,
        gemini_error: str | None,
    ) -> ExtractionRunResult:
        fallback_note = (
            "Extracted using local open-source OCR fallback; pharmacist verification required."
            if gemini_error is None
            else f"Gemini unavailable ({gemini_error}); used local open-source OCR fallback."
        )

        extracted_text = ""
        engine = "TESSERACT"

        if mime_type == "application/pdf":
            engine = "PYMUPDF"
            try:
                with pymupdf.open(stream=file_bytes, filetype="pdf") as doc:
                    max_pages = min(len(doc), 5)
                    text_parts = [doc[i].get_text("text") for i in range(max_pages)]
                    extracted_text = "\n".join(text_parts).strip()
                    if not extracted_text and max_pages > 0:
                        ocr_pages: list[str] = []
                        for i in range(max_pages):
                            pix = doc[i].get_pixmap(dpi=180)
                            img = Image.open(BytesIO(pix.tobytes("png")))
                            ocr_pages.append(pytesseract.image_to_string(img))
                        extracted_text = "\n".join(ocr_pages).strip()
                        engine = "TESSERACT"
            except Exception as exc:  # noqa: BLE001
                logger.warning("PDF extraction fallback failed: %s", exc)
                return ExtractionRunResult(
                    engine=engine,
                    model_name=None,
                    parsed=AIExtractionSchema(
                        overall_confidence=0.0,
                        is_readable=False,
                        warnings=[fallback_note, f"Document parse failed: {type(exc).__name__}"],
                        items=[],
                    ),
                    raw_payload={"error": str(exc), "gemini_error": gemini_error},
                )
        else:
            try:
                img = Image.open(BytesIO(file_bytes))
                extracted_text = pytesseract.image_to_string(img)
            except Exception as exc:  # noqa: BLE001
                logger.warning("Image OCR fallback failed: %s", exc)
                return ExtractionRunResult(
                    engine="TESSERACT",
                    model_name=None,
                    parsed=AIExtractionSchema(
                        overall_confidence=0.0,
                        is_readable=False,
                        warnings=[
                            fallback_note,
                            "Local Tesseract OCR binary unavailable or image unreadable; pharmacist manual review required.",
                        ],
                        items=[],
                    ),
                    raw_payload={
                        "ocr_error": str(exc),
                        "gemini_error": gemini_error,
                    },
                )

        parsed = _parse_ocr_text_conservatively(extracted_text, warning_note=fallback_note)
        return ExtractionRunResult(
            engine=engine,
            model_name="pymupdf/tesseract-fallback",
            parsed=parsed,
            raw_payload={
                "raw_text": extracted_text,
                "gemini_error": gemini_error,
                "parsed": parsed.model_dump(mode="json"),
            },
        )
