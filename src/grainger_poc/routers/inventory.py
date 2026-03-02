"""
routers/inventory.py — GET /warehouses, /products, /inventory, /query-logs
"""

import json

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session, joinedload

from grainger_poc.database import get_db
from grainger_poc.models import InventoryItem, Product, QueryLog, Warehouse

router = APIRouter()


@router.get("/warehouses")
def list_warehouses(db: Session = Depends(get_db)):
    return [w.to_dict() for w in db.query(Warehouse).filter_by(is_active=True).all()]


@router.get("/products")
def list_products(
    category: str | None = Query(None),
    search:   str | None = Query(None),
    limit:    int        = Query(50, le=200),
    db: Session = Depends(get_db),
):
    q = db.query(Product).filter_by(is_active=True)
    if category:
        q = q.filter(Product.category.ilike(f"%{category}%"))
    if search:
        q = q.filter(Product.name.ilike(f"%{search}%"))
    return [p.to_dict() for p in q.limit(limit).all()]


@router.get("/inventory")
def list_inventory(
    warehouse_id:   str | None = Query(None),
    low_stock_only: bool       = Query(False),
    limit:          int        = Query(50, le=500),
    db: Session = Depends(get_db),
):
    q = db.query(InventoryItem).options(
        joinedload(InventoryItem.product),
        joinedload(InventoryItem.warehouse),
    )
    if warehouse_id:
        q = q.filter(InventoryItem.warehouse_id == warehouse_id.upper())
    if low_stock_only:
        q = q.filter(InventoryItem.quantity_on_hand <= InventoryItem.reorder_point)
    return [i.to_dict() for i in q.limit(limit).all()]


@router.get("/query-logs")
def query_logs(limit: int = Query(20, le=100), db: Session = Depends(get_db)):
    logs = db.query(QueryLog).order_by(QueryLog.created_at.desc()).limit(limit).all()
    results = []
    for log in logs:
        try:
            tool_args = json.loads(log.tool_args) if log.tool_args else None
        except (json.JSONDecodeError, TypeError):
            tool_args = None
        results.append({
            "log_id":      log.log_id,
            "user_query":  log.user_query,
            "tool_called": log.tool_called,
            "tool_args":   tool_args,
            "latency_ms":  log.latency_ms,
            "created_at":  log.created_at.isoformat() if log.created_at else None,
        })
    return results
