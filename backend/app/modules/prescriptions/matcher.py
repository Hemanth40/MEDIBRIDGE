"""Deterministic catalogue matcher mapping extracted lines to active medicines."""

from dataclasses import dataclass
from decimal import Decimal, ROUND_HALF_UP
from difflib import SequenceMatcher
import re
import uuid

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.modules.medicines.models import Medicine

MATCH_THRESHOLD = 0.60


def _norm(value: str | None) -> str:
    if not value:
        return ""
    return re.sub(r"\s+", " ", re.sub(r"[^a-z0-9.\s]", " ", value.lower())).strip()


@dataclass(frozen=True, slots=True)
class CatalogueMatch:
    medicine_id: uuid.UUID | None
    score: Decimal | None


class PrescriptionCatalogueMatcher:
    """Matches extracted medicine names/strengths against active catalogue items."""

    def __init__(self, db: AsyncSession) -> None:
        self.db = db

    async def load_active_catalogue(self) -> list[Medicine]:
        stmt = (
            select(Medicine)
            .options(selectinload(Medicine.ingredients))
            .where(Medicine.is_active.is_(True))
        )
        return list((await self.db.execute(stmt)).scalars().all())

    def match_item(
        self,
        *,
        catalogue: list[Medicine],
        extracted_name: str | None,
        extracted_strength: str | None,
        extracted_form: str | None,
    ) -> CatalogueMatch:
        name_q = _norm(extracted_name)
        if not name_q:
            return CatalogueMatch(medicine_id=None, score=None)

        strength_q = _norm(extracted_strength).replace(" ", "")
        form_q = (extracted_form or "").strip().upper()

        best_id: uuid.UUID | None = None
        best_score = 0.0

        for med in catalogue:
            candidates = [_norm(med.brand_name), _norm(med.generic_name)]
            candidates.extend(_norm(ing.ingredient_name) for ing in med.ingredients)

            name_sim = max(
                (
                    1.0
                    if name_q == c or name_q in c or c in name_q
                    else SequenceMatcher(None, name_q, c).ratio()
                )
                for c in candidates
                if c
            )

            # Weight strength and dosage form bonus cleanly
            bonus = 0.0
            med_strength = _norm(med.strength).replace(" ", "")
            if strength_q and med_strength:
                if strength_q == med_strength:
                    bonus += 0.12
                elif strength_q in med_strength or med_strength in strength_q:
                    bonus += 0.06
                else:
                    bonus -= 0.08

            if form_q and med.dosage_form.upper() == form_q:
                bonus += 0.05

            score = min(1.0, max(0.0, name_sim + bonus))
            if score > best_score:
                best_score = score
                best_id = med.id

        if best_id is not None and best_score >= MATCH_THRESHOLD:
            rounded = Decimal(str(best_score)).quantize(
                Decimal("0.001"), rounding=ROUND_HALF_UP
            )
            return CatalogueMatch(medicine_id=best_id, score=rounded)

        return CatalogueMatch(medicine_id=None, score=None)
