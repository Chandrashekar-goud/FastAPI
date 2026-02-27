"""
models.py — SQLAlchemy ORM models for Grainger Inventory Intelligence POC
"""

from datetime import datetime
from sqlalchemy import (
    Boolean, Column, DateTime, Date, Float, Integer,
    String, Text, ForeignKey, Enum, create_engine
)
from sqlalchemy.orm import DeclarativeBase, relationship
import enum


class Base(DeclarativeBase):
    pass


class POStatus(str, enum.Enum):
    pending = "pending"
    confirmed = "confirmed"
    shipped = "shipped"
    received = "received"


class Supplier(Base):
    __tablename__ = "suppliers"

    supplier_id = Column(String, primary_key=True)
    name = Column(String, nullable=False)
    contact_email = Column(String)
    phone = Column(String)
    country = Column(String, default="USA")
    reliability_score = Column(Float, default=0.85)  # 0.0–1.0
    is_preferred = Column(Boolean, default=False)

    products = relationship("Product", back_populates="supplier")
    purchase_orders = relationship("PurchaseOrder", back_populates="supplier")

    def to_dict(self):
        return {
            "supplier_id": self.supplier_id,
            "name": self.name,
            "contact_email": self.contact_email,
            "country": self.country,
            "reliability_score": self.reliability_score,
            "is_preferred": self.is_preferred,
        }


class Warehouse(Base):
    __tablename__ = "warehouses"

    warehouse_id = Column(String, primary_key=True)  # e.g. "CHI"
    name = Column(String, nullable=False)
    city = Column(String)
    state = Column(String)
    region = Column(String)
    manager_email = Column(String)
    is_active = Column(Boolean, default=True)

    inventory_items = relationship("InventoryItem", back_populates="warehouse")
    purchase_orders = relationship("PurchaseOrder", back_populates="warehouse")

    def to_dict(self):
        return {
            "warehouse_id": self.warehouse_id,
            "name": self.name,
            "city": self.city,
            "state": self.state,
            "region": self.region,
            "is_active": self.is_active,
        }


class Product(Base):
    __tablename__ = "products"

    product_id = Column(String, primary_key=True)  # SKU
    name = Column(String, nullable=False)
    category = Column(String)
    supplier_id = Column(String, ForeignKey("suppliers.supplier_id"))
    unit_price = Column(Float)
    unit_of_measure = Column(String, default="each")
    lead_time_days = Column(Integer, default=5)
    is_active = Column(Boolean, default=True)

    supplier = relationship("Supplier", back_populates="products")
    inventory_items = relationship("InventoryItem", back_populates="product")
    purchase_orders = relationship("PurchaseOrder", back_populates="product")

    def to_dict(self):
        return {
            "product_id": self.product_id,
            "name": self.name,
            "category": self.category,
            "supplier_id": self.supplier_id,
            "unit_price": self.unit_price,
            "unit_of_measure": self.unit_of_measure,
            "lead_time_days": self.lead_time_days,
        }


class InventoryItem(Base):
    __tablename__ = "inventory_items"

    inventory_id = Column(String, primary_key=True)
    product_id = Column(String, ForeignKey("products.product_id"))
    warehouse_id = Column(String, ForeignKey("warehouses.warehouse_id"))
    quantity_on_hand = Column(Integer, default=0)
    reorder_point = Column(Integer, default=20)
    reorder_quantity = Column(Integer, default=100)
    last_restocked_at = Column(DateTime, default=datetime.utcnow)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)

    product = relationship("Product", back_populates="inventory_items")
    warehouse = relationship("Warehouse", back_populates="inventory_items")

    def to_dict(self):
        return {
            "inventory_id": self.inventory_id,
            "product_id": self.product_id,
            "product_name": self.product.name if self.product else None,
            "category": self.product.category if self.product else None,
            "warehouse_id": self.warehouse_id,
            "warehouse_name": self.warehouse.name if self.warehouse else None,
            "quantity_on_hand": self.quantity_on_hand,
            "reorder_point": self.reorder_point,
            "reorder_quantity": self.reorder_quantity,
            "shortage": max(0, self.reorder_point - self.quantity_on_hand),
            "status": "CRITICAL" if self.quantity_on_hand == 0
                      else "LOW" if self.quantity_on_hand <= self.reorder_point
                      else "OK",
            "last_restocked_at": self.last_restocked_at.isoformat() if self.last_restocked_at else None,
        }


class PurchaseOrder(Base):
    __tablename__ = "purchase_orders"

    po_id = Column(String, primary_key=True)
    product_id = Column(String, ForeignKey("products.product_id"))
    supplier_id = Column(String, ForeignKey("suppliers.supplier_id"))
    warehouse_id = Column(String, ForeignKey("warehouses.warehouse_id"))
    quantity_ordered = Column(Integer)
    status = Column(Enum(POStatus), default=POStatus.pending)
    created_at = Column(DateTime, default=datetime.utcnow)
    expected_delivery = Column(Date)
    total_cost = Column(Float)

    product = relationship("Product", back_populates="purchase_orders")
    supplier = relationship("Supplier", back_populates="purchase_orders")
    warehouse = relationship("Warehouse", back_populates="purchase_orders")

    def to_dict(self):
        return {
            "po_id": self.po_id,
            "product_id": self.product_id,
            "product_name": self.product.name if self.product else None,
            "supplier_name": self.supplier.name if self.supplier else None,
            "warehouse_id": self.warehouse_id,
            "quantity_ordered": self.quantity_ordered,
            "status": self.status.value if self.status else None,
            "created_at": self.created_at.isoformat() if self.created_at else None,
            "expected_delivery": self.expected_delivery.isoformat() if self.expected_delivery else None,
            "total_cost": self.total_cost,
        }


class QueryLog(Base):
    __tablename__ = "query_logs"

    log_id = Column(String, primary_key=True)
    session_id = Column(String)
    user_query = Column(Text)
    tool_called = Column(String)
    tool_args = Column(Text)  # JSON string
    result_summary = Column(Text)
    latency_ms = Column(Integer)
    created_at = Column(DateTime, default=datetime.utcnow)
