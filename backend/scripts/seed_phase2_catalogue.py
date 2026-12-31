"""Idempotent development catalogue seed script for Phase 2."""

import asyncio
from decimal import Decimal
import sys
from pathlib import Path

from dotenv import load_dotenv
from sqlalchemy import select

BACKEND_DIR = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(BACKEND_DIR))
load_dotenv(BACKEND_DIR / ".env")

from app.core.database import AsyncSessionLocal
from app.modules.medicines.models import Category, Medicine, MedicineIngredient

SEED_CATEGORIES = [
    ("Fever & Pain", "fever-pain", "Antipyretics and analgesics", "thermometer", 1),
    ("Allergy & Cold", "allergy-cold", "Antihistamines and cough relief", "wind", 2),
    ("Antibiotics", "antibiotics", "Prescription-only antibacterial medicines", "shield", 3),
    ("Diabetes Care", "diabetes-care", "Blood glucose management", "activity", 4),
    ("Digestive Care", "digestive-care", "Acidity, gastric and hydration care", "heart", 5),
]

SEED_MEDICINES = [
    {
        "category_slug": "fever-pain",
        "sku": "MED-PARA-500",
        "brand_name": "Dolo 500",
        "generic_name": "Paracetamol",
        "strength": "500 mg",
        "dosage_form": "TABLET",
        "pack_size": "Strip of 15 tablets",
        "manufacturer": "Micro Labs Synthetic",
        "description": "Trusted antipyretic and mild-to-moderate analgesic.",
        "storage_instructions": "Store below 25°C in a dry place.",
        "mrp": Decimal("34.00"),
        "selling_price": Decimal("28.00"),
        "rx_required": False,
        "schedule_class": "OTC",
        "ingredients": [("Acetaminophen (Paracetamol)", "500 mg")],
    },
    {
        "category_slug": "allergy-cold",
        "sku": "MED-CET-10",
        "brand_name": "Cetzine 10",
        "generic_name": "Cetirizine Hydrochloride",
        "strength": "10 mg",
        "dosage_form": "TABLET",
        "pack_size": "Strip of 10 tablets",
        "manufacturer": "Dr. Reddy Synthetic",
        "description": "Non-drowsy second-generation antihistamine for allergic rhinitis.",
        "storage_instructions": "Keep away from moisture and direct sunlight.",
        "mrp": Decimal("62.00"),
        "selling_price": Decimal("56.00"),
        "rx_required": False,
        "schedule_class": "OTC",
        "ingredients": [("Cetirizine Hydrochloride", "10 mg")],
    },
    {
        "category_slug": "antibiotics",
        "sku": "MED-AMOX-500",
        "brand_name": "Mox 500",
        "generic_name": "Amoxicillin",
        "strength": "500 mg",
        "dosage_form": "CAPSULE",
        "pack_size": "Strip of 10 capsules",
        "manufacturer": "Sun Pharma Synthetic",
        "description": "Broad-spectrum penicillin antibiotic. Requires valid prescription.",
        "storage_instructions": "Store in a cool, dry place below 25°C.",
        "mrp": Decimal("132.00"),
        "selling_price": Decimal("120.00"),
        "rx_required": True,
        "schedule_class": "H",
        "ingredients": [("Amoxicillin Trihydrate", "500 mg")],
    },
    {
        "category_slug": "antibiotics",
        "sku": "MED-AZI-500",
        "brand_name": "Azithral 500",
        "generic_name": "Azithromycin",
        "strength": "500 mg",
        "dosage_form": "TABLET",
        "pack_size": "Strip of 5 tablets",
        "manufacturer": "Alembic Synthetic",
        "description": "Macrolide antibiotic prescribed for respiratory and bacterial infections.",
        "storage_instructions": "Store below 30°C.",
        "mrp": Decimal("130.00"),
        "selling_price": Decimal("118.00"),
        "rx_required": True,
        "schedule_class": "H",
        "ingredients": [("Azithromycin Dihydrate", "500 mg")],
    },
    {
        "category_slug": "diabetes-care",
        "sku": "MED-MET-500",
        "brand_name": "Glycomet 500 SR",
        "generic_name": "Metformin Hydrochloride",
        "strength": "500 mg",
        "dosage_form": "TABLET",
        "pack_size": "Strip of 20 tablets",
        "manufacturer": "USV Synthetic",
        "description": "Sustained-release oral antihyperglycemic for Type 2 diabetes.",
        "storage_instructions": "Store below 25°C.",
        "mrp": Decimal("52.00"),
        "selling_price": Decimal("46.00"),
        "rx_required": True,
        "schedule_class": "H",
        "ingredients": [("Metformin Hydrochloride", "500 mg")],
    },
    {
        "category_slug": "digestive-care",
        "sku": "MED-PAN-40",
        "brand_name": "Pan 40",
        "generic_name": "Pantoprazole Sodium",
        "strength": "40 mg",
        "dosage_form": "TABLET",
        "pack_size": "Strip of 15 tablets",
        "manufacturer": "Alkem Synthetic",
        "description": "Proton-pump inhibitor for acid reflux and gastro-esophageal relief.",
        "storage_instructions": "Store away from heat and moisture.",
        "mrp": Decimal("165.00"),
        "selling_price": Decimal("145.00"),
        "rx_required": False,
        "schedule_class": "OTC",
        "ingredients": [("Pantoprazole Sodium", "40 mg")],
    },
    {
        "category_slug": "allergy-cold",
        "sku": "MED-COUGH-100",
        "brand_name": "Ascoril D Junior",
        "generic_name": "Dextromethorphan + Chlorpheniramine",
        "strength": "10 mg/5 ml",
        "dosage_form": "SYRUP",
        "pack_size": "100 ml bottle",
        "manufacturer": "Glenmark Synthetic",
        "description": "Cough suppressant syrup for dry cough and throat irritation.",
        "storage_instructions": "Keep bottle tightly closed below 25°C.",
        "mrp": Decimal("115.00"),
        "selling_price": Decimal("98.00"),
        "rx_required": False,
        "schedule_class": "OTC",
        "ingredients": [
            ("Dextromethorphan Hydrobromide", "10 mg/5 ml"),
            ("Chlorpheniramine Maleate", "2 mg/5 ml"),
        ],
    },
    {
        "category_slug": "digestive-care",
        "sku": "MED-ORS-21",
        "brand_name": "Electral ORS",
        "generic_name": "Oral Rehydration Salts IP",
        "strength": "21.8 g",
        "dosage_form": "POWDER",
        "pack_size": "Pack of 1 sachet (21.8 g)",
        "manufacturer": "FDC Synthetic",
        "description": "WHO-formula electrolyte powder for dehydration recovery.",
        "storage_instructions": "Dissolve full sachet in 1L clean drinking water.",
        "mrp": Decimal("24.00"),
        "selling_price": Decimal("22.00"),
        "rx_required": False,
        "schedule_class": "OTC",
        "ingredients": [
            ("Sodium Chloride + Potassium Chloride + Dextrose", "21.8 g"),
        ],
    },
]


async def seed_catalogue() -> None:
    async with AsyncSessionLocal() as db:
        cat_map: dict[str, Category] = {}
        for name, slug, desc, icon, sort_order in SEED_CATEGORIES:
            existing = (
                await db.execute(select(Category).where(Category.slug == slug))
            ).scalar_one_or_none()
            if existing is None:
                cat = Category(
                    name=name,
                    slug=slug,
                    description=desc,
                    icon_name=icon,
                    sort_order=sort_order,
                    is_active=True,
                )
                db.add(cat)
                await db.flush()
                cat_map[slug] = cat
            else:
                cat_map[slug] = existing

        created_count = 0
        for item in SEED_MEDICINES:
            existing_med = (
                await db.execute(select(Medicine).where(Medicine.sku == item["sku"]))
            ).scalar_one_or_none()
            if existing_med is not None:
                continue

            med = Medicine(
                category_id=cat_map[item["category_slug"]].id,
                sku=item["sku"],
                brand_name=item["brand_name"],
                generic_name=item["generic_name"],
                strength=item["strength"],
                dosage_form=item["dosage_form"],
                pack_size=item["pack_size"],
                manufacturer=item["manufacturer"],
                description=item["description"],
                storage_instructions=item["storage_instructions"],
                mrp=item["mrp"],
                selling_price=item["selling_price"],
                rx_required=item["rx_required"],
                schedule_class=item["schedule_class"],
                is_active=True,
            )
            for idx, (ing_name, ing_strength) in enumerate(item["ingredients"]):
                med.ingredients.append(
                    MedicineIngredient(
                        ingredient_name=ing_name,
                        strength_value=ing_strength,
                        is_primary=(idx == 0),
                    )
                )
            db.add(med)
            created_count += 1

        await db.commit()
        print(f"Catalogue seed complete. Added {created_count} new medicines across {len(cat_map)} categories.")


if __name__ == "__main__":
    asyncio.run(seed_catalogue())
