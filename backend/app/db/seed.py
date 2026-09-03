"""Seed the database with clearly-labelled DEMO data.

READ THIS BEFORE USING ANY NUMBER IN HERE
-----------------------------------------
Every figure below is a PLACEHOLDER, invented to make the application
demonstrable. None of it comes from Raise Industries.

- The size limits and tolerances are plausible for a bright bar plant in
  general. They are not Raise Industries' actual capability.
- The material rates are round numbers, not market prices.
- The customers are fictional. Any resemblance to a real company is accidental.
- The stock quantities are made up.

Every seeded row carries ``is_demo_data=True``, and the API reports that flag,
so a user is never left wondering whether a number is real. Replacing this data
with verified figures is what ``docs/FACTORY_DATA_REQUIRED.md`` is for.

Run with:  python -m app.db.seed
"""

from __future__ import annotations

import logging
from datetime import date
from decimal import Decimal

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.security import hash_password
from app.db.session import SessionLocal, engine
from app.domain.materials import REFERENCE_MATERIALS
from app.models import (
    Base,
    Customer,
    InventoryItem,
    KnowledgeDocument,
    Material,
    MaterialRate,
    ProcessCapability,
    User,
    UserRole,
)

logger = logging.getLogger("raiseiq.seed")

DEMO_PASSWORD = "demo-password-123"

#: Demo staff accounts, one per role, so every permission path can be tried.
DEMO_USERS: list[tuple[str, str, UserRole]] = [
    ("admin@raiseiq.demo", "Demo Administrator", UserRole.ADMIN),
    ("sales@raiseiq.demo", "Demo Sales Executive", UserRole.SALES),
    ("costing@raiseiq.demo", "Demo Costing Engineer", UserRole.COSTING),
    ("management@raiseiq.demo", "Demo Management", UserRole.MANAGEMENT),
    ("production@raiseiq.demo", "Demo Production Planner", UserRole.PRODUCTION),
    ("viewer@raiseiq.demo", "Demo Viewer", UserRole.VIEWER),
]

#: FICTIONAL customers. Not real companies.
DEMO_CUSTOMERS: list[dict] = [
    {
        "company_name": "DEMO Auto Components Pvt Ltd",
        "contact_person": "Purchase Head (demo)",
        "phone": "+91 00000 00001",
        "email": "purchase@demo-auto.example",
        "billing_address": "Plot 00, Industrial Area, Faridabad (DEMO ADDRESS)",
        "delivery_address": "Plot 00, Industrial Area, Faridabad (DEMO ADDRESS)",
        "gst_number": "00AAAAA0000A0Z0",
        "payment_terms": "30 days from invoice (DEMO)",
        "notes": "DEMO DATA - fictional customer for demonstration only.",
    },
    {
        "company_name": "DEMO Precision Engineering Works",
        "contact_person": "Proprietor (demo)",
        "phone": "+91 00000 00002",
        "email": "info@demo-precision.example",
        "billing_address": "Unit 00, Sector 00, Gurugram (DEMO ADDRESS)",
        "payment_terms": "Advance against proforma (DEMO)",
        "notes": "DEMO DATA - fictional customer for demonstration only.",
    },
    {
        "company_name": "DEMO Fasteners India",
        "contact_person": "Sourcing Manager (demo)",
        "phone": "+91 00000 00003",
        "email": "sourcing@demo-fasteners.example",
        "billing_address": "Khasra 00, Ludhiana (DEMO ADDRESS)",
        "payment_terms": "45 days (DEMO)",
        "notes": "DEMO DATA - fictional customer for demonstration only.",
    },
]

#: PLACEHOLDER capability. NOT Raise Industries' real limits.
#: See docs/FACTORY_DATA_REQUIRED.md section 1.
DEMO_CAPABILITIES: list[dict] = [
    {
        "shape": "round",
        "min_size_mm": 8.0,
        "max_size_mm": 120.0,
        "min_length_mm": 1000.0,
        "max_length_mm": 6500.0,
        "tolerance_grades": "h9,h10,h11",
        "available_processes": "drawing,peeling,straightening,cutting",
        "supported_families": "carbon_steel,alloy_steel",
        "standard_lead_time_days": 21,
    },
    {
        "shape": "square",
        "min_size_mm": 8.0,
        "max_size_mm": 75.0,
        "min_length_mm": 1000.0,
        "max_length_mm": 6000.0,
        "tolerance_grades": "h10,h11",
        "available_processes": "drawing,straightening,cutting",
        "supported_families": "carbon_steel,alloy_steel",
        "standard_lead_time_days": 25,
    },
    {
        "shape": "hex",
        "min_size_mm": 8.0,
        "max_size_mm": 65.0,
        "min_length_mm": 1000.0,
        "max_length_mm": 6000.0,
        "tolerance_grades": "h10,h11",
        "available_processes": "drawing,straightening,cutting",
        "supported_families": "carbon_steel,alloy_steel",
        "standard_lead_time_days": 25,
    },
    {
        "shape": "flat",
        "min_size_mm": 10.0,
        "max_size_mm": 100.0,
        "min_length_mm": 1000.0,
        "max_length_mm": 6000.0,
        "tolerance_grades": "h11",
        "available_processes": "drawing,straightening,cutting",
        "supported_families": "carbon_steel",
        "standard_lead_time_days": 28,
    },
]

#: PLACEHOLDER rates in rupees per kg. NOT market prices, NOT company rates.
#: See docs/FACTORY_DATA_REQUIRED.md section 2.
DEMO_RATES: dict[str, str] = {
    "EN8": "62.00",
    "EN9": "64.00",
    "EN19": "78.00",
    "EN24": "86.00",
    "EN31": "95.00",
    "C45": "63.00",
    "MS": "55.00",
    "SS304": "215.00",
    "SS316": "310.00",
    "SS410": "180.00",
}

#: PLACEHOLDER stock.
DEMO_INVENTORY: list[dict] = [
    {"material_code": "EN8", "shape": "round", "size_mm": 30.0, "available_weight_kg": 8200.0,
     "reserved_weight_kg": 1200.0, "location": "DEMO Yard A"},
    {"material_code": "EN8", "shape": "round", "size_mm": 45.0, "available_weight_kg": 5400.0,
     "reserved_weight_kg": 0.0, "location": "DEMO Yard A"},
    {"material_code": "EN19", "shape": "round", "size_mm": 42.0, "available_weight_kg": 3100.0,
     "reserved_weight_kg": 900.0, "location": "DEMO Yard B"},
    {"material_code": "SS304", "shape": "hex", "size_mm": 27.0, "available_weight_kg": 700.0,
     "reserved_weight_kg": 0.0, "location": "DEMO Yard B"},
    {"material_code": "EN8", "shape": "flat", "size_mm": 52.0, "available_weight_kg": 2400.0,
     "reserved_weight_kg": 400.0, "location": "DEMO Yard C"},
]

#: PLACEHOLDER reference documents for the knowledge base.
DEMO_DOCUMENTS: list[dict] = [
    {
        "title": "DEMO - Bright Bar Tolerance Reference",
        "doc_type": "tolerance_reference",
        "content": (
            "DEMO DOCUMENT - PLACEHOLDER CONTENT, NOT A REAL COMPANY STANDARD.\n\n"
            "ISO h-grade tolerances for drawn bright bar. A lower grade number is a "
            "tighter tolerance: h9 is tighter than h10, which is tighter than h11.\n\n"
            "Typical achievable grades on drawn round bar in this demo configuration "
            "are h9 to h11. Grades tighter than h9 require ground bar and are treated "
            "as a management review item.\n\n"
            "Tolerance is applied to the diameter. Straightness is specified "
            "separately, usually in mm per metre."
        ),
    },
    {
        "title": "DEMO - Material Grade Equivalence Notes",
        "doc_type": "grade_table",
        "content": (
            "DEMO DOCUMENT - PLACEHOLDER CONTENT, NOT A REAL COMPANY STANDARD.\n\n"
            "EN8 is a medium carbon steel, broadly comparable to BS 080M40 and to "
            "AISI/SAE 1040 in composition. EN9 is a higher carbon grade, comparable "
            "to 070M55.\n\n"
            "EN19 is a chromium-molybdenum alloy steel, comparable to 709M40 and "
            "AISI 4140. EN24 is a nickel-chromium-molybdenum steel comparable to "
            "817M40 and AISI 4340.\n\n"
            "IMPORTANT: equivalence is approximate. Any substitution must be "
            "confirmed with the customer in writing before production, because "
            "mechanical properties after heat treatment differ between grades."
        ),
    },
    {
        "title": "DEMO - Standard Quotation Terms",
        "doc_type": "quotation_terms",
        "content": (
            "DEMO DOCUMENT - PLACEHOLDER CONTENT, NOT REAL COMPANY TERMS.\n\n"
            "Quotation validity: 15 days from the date of issue.\n"
            "Payment terms: as agreed per customer; default 30 days from invoice.\n"
            "Freight: ex-works unless stated otherwise on the quotation.\n"
            "Taxes: GST extra as applicable at the prevailing rate.\n"
            "Tolerance: as specified on the quotation; if unstated, standard "
            "commercial tolerance applies.\n"
            "Test certificates: EN 10204 3.1 available on request; charges extra "
            "where third-party testing is required."
        ),
    },
    {
        "title": "DEMO - Packaging and Dispatch Guidelines",
        "doc_type": "packaging_rules",
        "content": (
            "DEMO DOCUMENT - PLACEHOLDER CONTENT, NOT A REAL COMPANY PROCEDURE.\n\n"
            "Standard packing for bright bar is loose bundles strapped at three "
            "points, with grade and heat number tagged at both ends of each bundle.\n\n"
            "Rust prevention: VCI paper wrapping is used for export consignments and "
            "for any bar with a ground or polished finish.\n\n"
            "Wooden boxes are used only where the customer specifically asks, and are "
            "charged separately as they are not part of the standard price."
        ),
    },
]


def seed_all(db: Session) -> dict[str, int]:
    """Insert demo data. Safe to run twice - existing rows are left alone."""
    counts: dict[str, int] = {}

    counts["users"] = _seed_users(db)
    counts["customers"] = _seed_customers(db)
    counts["materials"] = _seed_materials(db)
    counts["rates"] = _seed_rates(db)
    counts["capabilities"] = _seed_capabilities(db)
    counts["inventory"] = _seed_inventory(db)
    counts["documents"] = _seed_documents(db)

    db.commit()
    return counts


def _seed_users(db: Session) -> int:
    created = 0
    for email, name, role in DEMO_USERS:
        if db.scalar(select(User).where(User.email == email)):
            continue
        db.add(
            User(
                email=email,
                full_name=name,
                hashed_password=hash_password(DEMO_PASSWORD),
                role=role,
            )
        )
        created += 1
    return created


def _seed_customers(db: Session) -> int:
    created = 0
    for payload in DEMO_CUSTOMERS:
        if db.scalar(select(Customer).where(Customer.company_name == payload["company_name"])):
            continue
        db.add(Customer(**payload))
        created += 1
    return created


def _seed_materials(db: Session) -> int:
    created = 0
    for material in REFERENCE_MATERIALS.values():
        if db.scalar(select(Material).where(Material.code == material.code)):
            continue
        db.add(
            Material(
                code=material.code,
                name=material.name,
                density_g_per_cm3=material.density_g_per_cm3,
                family=material.family,
                aliases=",".join(material.aliases) or None,
            )
        )
        created += 1
    db.flush()
    return created


def _seed_rates(db: Session) -> int:
    created = 0
    for code, rate in DEMO_RATES.items():
        material = db.scalar(select(Material).where(Material.code == code))
        if material is None:
            continue
        if db.scalar(select(MaterialRate).where(MaterialRate.material_id == material.id)):
            continue
        db.add(
            MaterialRate(
                material_id=material.id,
                rate_per_kg=Decimal(rate),
                effective_from=date.today(),
                source="DEMO DATA - placeholder rate, not a market or company price",
                is_demo_data=True,
                notes="Replace with a verified rate before quoting anything real.",
            )
        )
        created += 1
    return created


def _seed_capabilities(db: Session) -> int:
    created = 0
    for payload in DEMO_CAPABILITIES:
        if db.scalar(select(ProcessCapability).where(ProcessCapability.shape == payload["shape"])):
            continue
        db.add(
            ProcessCapability(
                **payload,
                is_demo_data=True,
                notes="DEMO capability. Replace with Raise Industries' verified limits.",
            )
        )
        created += 1
    return created


def _seed_inventory(db: Session) -> int:
    created = 0
    for payload in DEMO_INVENTORY:
        exists = db.scalar(
            select(InventoryItem).where(
                InventoryItem.material_code == payload["material_code"],
                InventoryItem.shape == payload["shape"],
                InventoryItem.size_mm == payload["size_mm"],
            )
        )
        if exists:
            continue
        db.add(InventoryItem(**payload, is_demo_data=True))
        created += 1
    return created


def _seed_documents(db: Session) -> int:
    created = 0
    for payload in DEMO_DOCUMENTS:
        if db.scalar(select(KnowledgeDocument).where(KnowledgeDocument.title == payload["title"])):
            continue
        db.add(KnowledgeDocument(**payload, is_demo_data=True))
        created += 1
    return created


def main() -> None:  # pragma: no cover - entry point
    logging.basicConfig(level=logging.INFO, format="%(message)s")
    Base.metadata.create_all(engine)
    with SessionLocal() as db:
        counts = seed_all(db)

    logger.info("Demo data seeded: %s", counts)
    logger.info("")
    logger.info("Demo sign-in accounts (password for all: %s):", DEMO_PASSWORD)
    for email, name, role in DEMO_USERS:
        logger.info("  %-28s %-26s %s", email, name, role.value)
    logger.info("")
    logger.info("EVERYTHING SEEDED IS PLACEHOLDER DATA, NOT RAISE INDUSTRIES DATA.")


if __name__ == "__main__":  # pragma: no cover
    main()
