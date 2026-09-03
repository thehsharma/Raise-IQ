"""Feasibility and inventory schemas (Modules F and M)."""

from __future__ import annotations

from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field

from app.models.enums import FeasibilityVerdict


class CheckResponse(BaseModel):
    """One rule that was applied, and what it concluded."""

    name: str
    passed: bool
    verdict: FeasibilityVerdict
    message: str


class AvailabilityResponse(BaseModel):
    required_kg: float
    available_kg: float
    reserved_kg: float
    usable_kg: float
    shortage_kg: float
    purchase_required: bool
    matching_locations: list[str]
    note: str
    is_demo_data: bool


class FeasibilityResponse(BaseModel):
    """The engine's verdict, with all of its working shown.

    Reasons, warnings, required actions and assumptions are all returned
    separately rather than as one blob of text, so the UI can show a reviewer
    what to *do* apart from what merely happened.
    """

    rfq_item_id: int
    verdict: FeasibilityVerdict
    is_quotable: bool
    checks: list[CheckResponse]
    reasons: list[str]
    warnings: list[str]
    required_actions: list[str]
    assumptions: list[str]
    inventory: AvailabilityResponse


class InventoryBase(BaseModel):
    material_code: str = Field(min_length=1, max_length=64)
    shape: str = Field(min_length=1, max_length=32)
    size_mm: float = Field(gt=0)
    length_mm: float | None = Field(default=None, gt=0)
    available_weight_kg: float = Field(default=0, ge=0)
    reserved_weight_kg: float = Field(default=0, ge=0)
    location: str | None = Field(default=None, max_length=128)


class InventoryCreate(InventoryBase):
    pass


class InventoryUpdate(BaseModel):
    available_weight_kg: float | None = Field(default=None, ge=0)
    reserved_weight_kg: float | None = Field(default=None, ge=0)
    location: str | None = Field(default=None, max_length=128)


class InventoryResponse(InventoryBase):
    model_config = ConfigDict(from_attributes=True)

    id: int
    usable_weight_kg: float
    is_demo_data: bool
    updated_at: datetime


class ReservationRequest(BaseModel):
    weight_kg: float = Field(gt=0)


class CapabilityResponse(BaseModel):
    """A configured plant capability rule."""

    model_config = ConfigDict(from_attributes=True)

    id: int
    shape: str
    min_size_mm: float
    max_size_mm: float
    min_length_mm: float | None
    max_length_mm: float | None
    tolerance_grades: str | None
    available_processes: str | None
    supported_families: str | None
    standard_lead_time_days: int | None
    is_demo_data: bool
    is_active: bool
    notes: str | None


class CapabilityUpdate(BaseModel):
    """Correcting a capability limit is a data edit, not a code change."""

    min_size_mm: float | None = Field(default=None, gt=0)
    max_size_mm: float | None = Field(default=None, gt=0)
    min_length_mm: float | None = Field(default=None, gt=0)
    max_length_mm: float | None = Field(default=None, gt=0)
    tolerance_grades: str | None = None
    available_processes: str | None = None
    supported_families: str | None = None
    standard_lead_time_days: int | None = Field(default=None, ge=0)
    is_active: bool | None = None
    notes: str | None = None
    #: Set false once a real figure replaces the placeholder.
    is_demo_data: bool | None = None
