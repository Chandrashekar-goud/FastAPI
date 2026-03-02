"""
seed_data.py — Populate the database with realistic Grainger-style demo data.
Run once: python scripts/seed_data.py
"""

import sys
import os
from pathlib import Path

# Allow running as standalone script without `pip install -e .`
_project_root = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(_project_root / "src"))

# Load .env from project root so DATABASE_URL and GROQ_API_KEY are available
os.environ.setdefault("GROQ_API_KEY", "not-needed-for-seeding")

import uuid
import random
from datetime import datetime, timedelta, date
from grainger_poc.database import SessionLocal, init_db
from grainger_poc.models import Supplier, Warehouse, Product, InventoryItem, PurchaseOrder, POStatus


# ── Seed configuration ────────────────────────────────────────────────────────

SUPPLIERS = [
    {"supplier_id": "SUP-3M",    "name": "3M Industrial",        "country": "USA",    "reliability_score": 0.97, "is_preferred": True},
    {"supplier_id": "SUP-HON",   "name": "Honeywell Safety",     "country": "USA",    "reliability_score": 0.94, "is_preferred": True},
    {"supplier_id": "SUP-DEW",   "name": "DeWalt Professional",  "country": "USA",    "reliability_score": 0.91, "is_preferred": False},
    {"supplier_id": "SUP-STA",   "name": "Stanley Black & Decker","country": "USA",   "reliability_score": 0.88, "is_preferred": False},
    {"supplier_id": "SUP-MSC",   "name": "MSC Industrial",       "country": "USA",    "reliability_score": 0.85, "is_preferred": False},
    {"supplier_id": "SUP-FAB",   "name": "Fabtech Asia",         "country": "China",  "reliability_score": 0.72, "is_preferred": False},
]

WAREHOUSES = [
    {"warehouse_id": "CHI", "name": "Chicago North DC",     "city": "Chicago",     "state": "IL", "region": "Midwest",    "manager_email": "chi.mgr@grainger.com"},
    {"warehouse_id": "ATL", "name": "Atlanta Southeast DC", "city": "Atlanta",     "state": "GA", "region": "Southeast",  "manager_email": "atl.mgr@grainger.com"},
    {"warehouse_id": "DAL", "name": "Dallas Southwest DC",  "city": "Dallas",      "state": "TX", "region": "Southwest",  "manager_email": "dal.mgr@grainger.com"},
    {"warehouse_id": "LAX", "name": "Los Angeles West DC",  "city": "Los Angeles", "state": "CA", "region": "West",       "manager_email": "lax.mgr@grainger.com"},
    {"warehouse_id": "NYC", "name": "New York East DC",     "city": "Newark",      "state": "NJ", "region": "Northeast",  "manager_email": "nyc.mgr@grainger.com"},
]

PRODUCT_TEMPLATES = [
    # (name, category, supplier_id, unit_price, unit_of_measure, lead_time_days)
    # PPE
    ("Safety Gloves - Cut Resistant XL",    "PPE", "SUP-3M",  12.99, "pair",  3),
    ("Safety Gloves - Cut Resistant L",     "PPE", "SUP-3M",  12.99, "pair",  3),
    ("Safety Gloves - Latex Coated M",      "PPE", "SUP-3M",   8.49, "pair",  3),
    ("Hard Hat - Class E Yellow",           "PPE", "SUP-HON", 24.99, "each",  5),
    ("Hard Hat - Class E White",            "PPE", "SUP-HON", 24.99, "each",  5),
    ("Safety Glasses - Anti-Fog Clear",     "PPE", "SUP-3M",   6.99, "each",  4),
    ("Safety Glasses - Tinted",             "PPE", "SUP-3M",   7.49, "each",  4),
    ("N95 Respirator Mask (10-pack)",        "PPE", "SUP-3M",  18.99, "box",   7),
    ("Hi-Vis Safety Vest - Orange L/XL",    "PPE", "SUP-HON",  9.99, "each",  4),
    ("Hi-Vis Safety Vest - Yellow M",       "PPE", "SUP-HON",  9.99, "each",  4),
    ("Steel Toe Boot - Size 10",            "PPE", "SUP-HON", 89.99, "pair", 10),
    ("Steel Toe Boot - Size 11",            "PPE", "SUP-HON", 89.99, "pair", 10),
    ("Ear Plugs - Foam (200-pair box)",     "PPE", "SUP-3M",  22.50, "box",   3),
    ("Face Shield - Full Brim",             "PPE", "SUP-HON", 14.99, "each",  5),
    ("Knee Pads - Foam Insert",             "PPE", "SUP-MSC", 19.99, "pair",  6),
    # Electrical
    ("Electrical Tape - 3/4in Black (10pk)","Electrical", "SUP-3M",  11.99, "pack",  3),
    ("Wire Connectors - Assorted (100pk)",  "Electrical", "SUP-MSC", 14.99, "box",   5),
    ("Circuit Breaker - 20A Single Pole",   "Electrical", "SUP-MSC", 12.49, "each",  7),
    ("Extension Cord - 25ft 12AWG",         "Electrical", "SUP-STA", 28.99, "each",  5),
    ("Extension Cord - 50ft 14AWG",         "Electrical", "SUP-STA", 34.99, "each",  5),
    ("Conduit - 1/2in EMT 10ft",            "Electrical", "SUP-MSC",  6.99, "each",  6),
    ("GFCI Outlet - 15A White",             "Electrical", "SUP-MSC",  8.99, "each",  4),
    ("Wire Stripper - 10-22 AWG",           "Electrical", "SUP-DEW", 24.99, "each",  5),
    ("Multimeter - Digital Auto-Range",     "Electrical", "SUP-STA", 49.99, "each",  8),
    ("Cable Ties - 8in 100-pack",           "Electrical", "SUP-3M",   7.99, "pack",  3),
    # Tools
    ("Cordless Drill - 20V Max",            "Tools", "SUP-DEW", 129.99, "each", 10),
    ("Impact Driver - 20V Max",             "Tools", "SUP-DEW",  99.99, "each", 10),
    ("Circular Saw - 7-1/4in",              "Tools", "SUP-DEW", 119.99, "each", 10),
    ("Angle Grinder - 4-1/2in",             "Tools", "SUP-DEW",  79.99, "each",  8),
    ("Socket Set - 40-piece SAE/Metric",    "Tools", "SUP-STA",  59.99, "set",   7),
    ("Wrench Set - Combination 11-piece",   "Tools", "SUP-STA",  34.99, "set",   6),
    ("Screwdriver Set - 10-piece",          "Tools", "SUP-STA",  22.99, "set",   5),
    ("Hammer - 20oz Framing",               "Tools", "SUP-STA",  29.99, "each",  5),
    ("Level - 48in Magnetic",               "Tools", "SUP-STA",  39.99, "each",  6),
    ("Tape Measure - 25ft",                 "Tools", "SUP-STA",  14.99, "each",  4),
    ("Work Light - LED 5000 Lumen",         "Tools", "SUP-DEW",  69.99, "each",  7),
    ("Tool Bag - 18in Canvas",              "Tools", "SUP-MSC",  44.99, "each",  6),
    # Cleaning & Janitorial
    ("Mop Head - Cotton 24oz",              "Janitorial", "SUP-FAB",  6.99, "each",  5),
    ("Mop Bucket with Wringer - 35qt",      "Janitorial", "SUP-FAB", 39.99, "each",  7),
    ("Floor Cleaner Concentrate - 1gal",    "Janitorial", "SUP-MSC", 18.99, "each",  4),
    ("Industrial Trash Bags 55gal (100pk)", "Janitorial", "SUP-FAB", 42.99, "box",   5),
    ("Paper Towels - 12-roll Case",         "Janitorial", "SUP-FAB", 24.99, "case",  3),
    ("Hand Soap - Gallon Refill",           "Janitorial", "SUP-MSC", 12.99, "each",  4),
    ("Disinfectant Spray - 12-pack",        "Janitorial", "SUP-3M",  36.99, "case",  5),
    # Storage & Shelving
    ("Storage Bin - 12x8x6 Blue",           "Storage", "SUP-FAB",  4.99, "each",  5),
    ("Storage Bin - 18x11x9 Red",           "Storage", "SUP-FAB",  7.99, "each",  5),
    ("Wire Shelving - 48x18x72in",          "Storage", "SUP-MSC", 89.99, "each", 10),
    ("Pallet Jack - 5500lb Capacity",       "Storage", "SUP-MSC",499.99, "each", 14),
    ("Stretch Wrap - 18in x 1500ft",        "Storage", "SUP-FAB", 24.99, "roll",  5),
    ("Strapping Kit - Poly 3/4in",          "Storage", "SUP-FAB", 34.99, "kit",   6),
]


def random_date_past(days=60):
    return datetime.utcnow() - timedelta(days=random.randint(1, days))


def random_future_date(days_min=3, days_max=21):
    return date.today() + timedelta(days=random.randint(days_min, days_max))


def seed():
    init_db()
    db = SessionLocal()

    # ── Clear existing data ──────────────────────────────────────────────────
    for model in [PurchaseOrder, InventoryItem, Product, Warehouse, Supplier]:
        db.query(model).delete()
    db.commit()
    print("Cleared existing data.")

    # ── Suppliers ────────────────────────────────────────────────────────────
    for s in SUPPLIERS:
        db.add(Supplier(**s))
    db.commit()
    print(f"Seeded {len(SUPPLIERS)} suppliers.")

    # ── Warehouses ───────────────────────────────────────────────────────────
    for w in WAREHOUSES:
        db.add(Warehouse(**w))
    db.commit()
    print(f"Seeded {len(WAREHOUSES)} warehouses.")

    # ── Products ─────────────────────────────────────────────────────────────
    products = []
    for i, (name, category, supplier_id, unit_price, uom, lead_time) in enumerate(PRODUCT_TEMPLATES):
        sku = f"GWW-{category[:3].upper()}-{i+1:04d}"
        product = Product(
            product_id=sku,
            name=name,
            category=category,
            supplier_id=supplier_id,
            unit_price=unit_price,
            unit_of_measure=uom,
            lead_time_days=lead_time,
            is_active=True,
        )
        products.append(product)
        db.add(product)
    db.commit()
    print(f"Seeded {len(products)} products.")

    # ── Inventory Items (each product in each warehouse) ─────────────────────
    warehouse_ids = [w["warehouse_id"] for w in WAREHOUSES]
    inventory_items = []

    for product in products:
        for wh_id in warehouse_ids:
            # Create interesting data: ~25% items will be low stock, ~8% critical
            scenario = random.random()
            if scenario < 0.08:
                # CRITICAL — out of stock or nearly out
                qty = random.randint(0, 3)
                reorder_pt = random.randint(15, 30)
            elif scenario < 0.30:
                # LOW — below reorder point
                reorder_pt = random.randint(15, 40)
                qty = random.randint(1, reorder_pt - 1)
            else:
                # HEALTHY
                reorder_pt = random.randint(10, 30)
                qty = random.randint(reorder_pt + 1, reorder_pt * 4)

            item = InventoryItem(
                inventory_id=str(uuid.uuid4()),
                product_id=product.product_id,
                warehouse_id=wh_id,
                quantity_on_hand=qty,
                reorder_point=reorder_pt,
                reorder_quantity=random.choice([50, 100, 150, 200]),
                last_restocked_at=random_date_past(45),
            )
            inventory_items.append(item)
            db.add(item)

    db.commit()
    print(f"Seeded {len(inventory_items)} inventory records.")

    # ── Purchase Orders (open orders for some low-stock items) ───────────────
    po_count = 0
    low_stock = [i for i in inventory_items if i.quantity_on_hand <= i.reorder_point]
    sample_pos = random.sample(low_stock, min(40, len(low_stock)))

    for inv in sample_pos:
        product = db.query(Product).filter_by(product_id=inv.product_id).first()
        qty = random.randint(50, 200)
        status = random.choice([POStatus.pending, POStatus.confirmed, POStatus.shipped])
        po = PurchaseOrder(
            po_id=str(uuid.uuid4()),
            product_id=inv.product_id,
            supplier_id=product.supplier_id,
            warehouse_id=inv.warehouse_id,
            quantity_ordered=qty,
            status=status,
            created_at=random_date_past(10),
            expected_delivery=random_future_date(2, 14),
            total_cost=round(qty * product.unit_price, 2),
        )
        db.add(po)
        po_count += 1

    db.commit()
    print(f"Seeded {po_count} purchase orders.")

    db.close()
    print("\n✅ Database seeded successfully! Ready to demo.")

    # ── Print summary stats ──────────────────────────────────────────────────
    db = SessionLocal()
    total_inv = db.query(InventoryItem).count()
    low = db.query(InventoryItem).filter(
        InventoryItem.quantity_on_hand <= InventoryItem.reorder_point
    ).count()
    critical = db.query(InventoryItem).filter(InventoryItem.quantity_on_hand == 0).count()
    db.close()

    print(f"\n📊 Inventory Summary:")
    print(f"   Total records : {total_inv}")
    print(f"   Low stock     : {low}  ({100*low//total_inv}%)")
    print(f"   Out of stock  : {critical}")


if __name__ == "__main__":
    seed()
