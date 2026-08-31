"""Customer schemas (Module B)."""

from __future__ import annotations

from datetime import datetime

from pydantic import BaseModel, ConfigDict, EmailStr, Field


class CustomerBase(BaseModel):
    company_name: str = Field(min_length=1, max_length=255)
    contact_person: str | None = Field(default=None, max_length=255)
    phone: str | None = Field(default=None, max_length=50)
    email: EmailStr | None = None
    billing_address: str | None = None
    delivery_address: str | None = None
    gst_number: str | None = Field(default=None, max_length=32)
    payment_terms: str | None = Field(default=None, max_length=255)
    notes: str | None = None


class CustomerCreate(CustomerBase):
    pass


class CustomerUpdate(BaseModel):
    """Every field optional: a PATCH updates only what it mentions."""

    company_name: str | None = Field(default=None, min_length=1, max_length=255)
    contact_person: str | None = Field(default=None, max_length=255)
    phone: str | None = Field(default=None, max_length=50)
    email: EmailStr | None = None
    billing_address: str | None = None
    delivery_address: str | None = None
    gst_number: str | None = Field(default=None, max_length=32)
    payment_terms: str | None = Field(default=None, max_length=255)
    notes: str | None = None
    is_active: bool | None = None


class CustomerResponse(CustomerBase):
    model_config = ConfigDict(from_attributes=True)

    id: int
    is_active: bool
    created_at: datetime
    updated_at: datetime


class CustomerSummary(BaseModel):
    """Lightweight version for dropdowns and list views."""

    model_config = ConfigDict(from_attributes=True)

    id: int
    company_name: str
    contact_person: str | None = None
    is_active: bool


class CustomerHistory(BaseModel):
    """A customer's commercial history at a glance."""

    customer: CustomerResponse
    total_rfqs: int
    total_quotations: int
    total_orders: int
    total_order_value: float
    recent_rfqs: list["RFQSummaryForCustomer"]


class RFQSummaryForCustomer(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    rfq_number: str
    status: str
    created_at: datetime


CustomerHistory.model_rebuild()
