"""Inventory and plant capability endpoints (Modules M and F)."""

from __future__ import annotations

from fastapi import APIRouter, Depends, Query
from sqlalchemy import func, select

from app.api.deps import CurrentUser, DbSession, require_roles
from app.core.errors import InvalidInputError, NotFoundError
from app.models import AuditAction, InventoryItem, ProcessCapability, UserRole
from app.schemas.feasibility import (
    AvailabilityResponse,
    CapabilityResponse,
    CapabilityUpdate,
    InventoryCreate,
    InventoryResponse,
    InventoryUpdate,
    ReservationRequest,
)
from app.services import audit, inventory as inventory_service

router = APIRouter(tags=["inventory"])

STOCK_EDIT_ROLES = (UserRole.PRODUCTION, UserRole.COSTING, UserRole.ADMIN)


def _to_response(item: InventoryItem) -> InventoryResponse:
    return InventoryResponse(
        id=item.id,
        material_code=item.material_code,
        shape=item.shape,
        size_mm=item.size_mm,
        length_mm=item.length_mm,
        available_weight_kg=item.available_weight_kg,
        reserved_weight_kg=item.reserved_weight_kg,
        usable_weight_kg=item.usable_weight_kg,
        location=item.location,
        is_demo_data=item.is_demo_data,
        updated_at=item.updated_at,
    )


@router.get("/inventory", response_model=list[InventoryResponse], summary="List stock")
def list_inventory(
    db: DbSession,
    _user: CurrentUser,
    material_code: str | None = Query(default=None),
    shape: str | None = Query(default=None),
) -> list[InventoryResponse]:
    statement = select(InventoryItem).order_by(
        InventoryItem.material_code, InventoryItem.shape, InventoryItem.size_mm
    )
    if material_code:
        statement = statement.where(
            func.lower(InventoryItem.material_code) == material_code.lower()
        )
    if shape:
        statement = statement.where(func.lower(InventoryItem.shape) == shape.lower())
    return [_to_response(i) for i in db.scalars(statement)]


@router.get(
    "/inventory/availability",
    response_model=AvailabilityResponse,
    summary="Check stock against a requirement",
)
def check_availability(
    db: DbSession,
    _user: CurrentUser,
    material_code: str = Query(...),
    shape: str = Query(...),
    required_kg: float = Query(..., gt=0),
    size_mm: float | None = Query(default=None, gt=0),
) -> AvailabilityResponse:
    """How much of a requirement can be met from stock, and what must be bought."""
    result = inventory_service.check_availability(
        db, material_code=material_code, shape=shape, size_mm=size_mm, required_kg=required_kg
    )
    return AvailabilityResponse(**result.__dict__)


@router.post(
    "/inventory",
    response_model=InventoryResponse,
    status_code=201,
    summary="Add a stock item",
    dependencies=[Depends(require_roles(*STOCK_EDIT_ROLES))],
)
def create_inventory(
    payload: InventoryCreate, db: DbSession, actor: CurrentUser
) -> InventoryResponse:
    if payload.reserved_weight_kg > payload.available_weight_kg:
        raise InvalidInputError("Reserved weight cannot exceed available weight.")

    item = InventoryItem(**payload.model_dump(), is_demo_data=False)
    db.add(item)
    db.flush()
    audit.record(
        db, action=AuditAction.CREATE, entity_type="inventory", entity_id=item.id, user=actor,
        summary=f"Added {payload.available_weight_kg:g} kg of {payload.material_code} "
                f"{payload.shape} {payload.size_mm:g} mm",
    )
    db.commit()
    db.refresh(item)
    return _to_response(item)


@router.patch(
    "/inventory/{item_id}",
    response_model=InventoryResponse,
    summary="Update a stock item",
    dependencies=[Depends(require_roles(*STOCK_EDIT_ROLES))],
)
def update_inventory(
    item_id: int, payload: InventoryUpdate, db: DbSession, actor: CurrentUser
) -> InventoryResponse:
    item = db.get(InventoryItem, item_id)
    if item is None:
        raise NotFoundError(f"No inventory item with id {item_id}.")

    changes = payload.model_dump(exclude_unset=True)
    before = {name: getattr(item, name) for name in changes}
    for name, value in changes.items():
        setattr(item, name, value)

    if item.reserved_weight_kg > item.available_weight_kg:
        raise InvalidInputError(
            "Reserved weight cannot exceed available weight. Release the "
            "reservation first."
        )

    audit.record_field_changes(
        db, action=AuditAction.UPDATE, entity_type="inventory", entity_id=item.id,
        user=actor, before=before, after=changes,
    )
    db.commit()
    db.refresh(item)
    return _to_response(item)


@router.post(
    "/inventory/{item_id}/reserve",
    response_model=InventoryResponse,
    summary="Reserve stock",
    dependencies=[Depends(require_roles(*STOCK_EDIT_ROLES))],
)
def reserve(
    item_id: int, payload: ReservationRequest, db: DbSession, actor: CurrentUser
) -> InventoryResponse:
    item = inventory_service.reserve(db, item_id, payload.weight_kg)
    audit.record(
        db, action=AuditAction.UPDATE, entity_type="inventory", entity_id=item.id, user=actor,
        field_name="reserved_weight_kg", new_value=item.reserved_weight_kg,
        summary=f"Reserved {payload.weight_kg:g} kg",
    )
    db.commit()
    db.refresh(item)
    return _to_response(item)


@router.post(
    "/inventory/{item_id}/release",
    response_model=InventoryResponse,
    summary="Release a reservation",
    dependencies=[Depends(require_roles(*STOCK_EDIT_ROLES))],
)
def release(
    item_id: int, payload: ReservationRequest, db: DbSession, actor: CurrentUser
) -> InventoryResponse:
    item = inventory_service.release(db, item_id, payload.weight_kg)
    audit.record(
        db, action=AuditAction.UPDATE, entity_type="inventory", entity_id=item.id, user=actor,
        field_name="reserved_weight_kg", new_value=item.reserved_weight_kg,
        summary=f"Released {payload.weight_kg:g} kg",
    )
    db.commit()
    db.refresh(item)
    return _to_response(item)


# ---------------------------------------------------------------------------
# Plant capability - the rules the feasibility engine reads
# ---------------------------------------------------------------------------

@router.get(
    "/capabilities",
    response_model=list[CapabilityResponse],
    tags=["administration"],
    summary="List plant capability rules",
)
def list_capabilities(db: DbSession, _user: CurrentUser) -> list[CapabilityResponse]:
    """The rules the feasibility engine applies.

    ``is_demo_data`` marks a row that still holds a placeholder limit rather
    than a verified one from the plant.
    """
    rows = db.scalars(select(ProcessCapability).order_by(ProcessCapability.shape))
    return [CapabilityResponse.model_validate(r) for r in rows]


@router.patch(
    "/capabilities/{capability_id}",
    response_model=CapabilityResponse,
    tags=["administration"],
    summary="Correct a plant capability rule",
    dependencies=[Depends(require_roles(UserRole.ADMIN))],
)
def update_capability(
    capability_id: int, payload: CapabilityUpdate, db: DbSession, actor: CurrentUser
) -> CapabilityResponse:
    """Update a capability limit.

    This is the endpoint that turns RaiseIQ from a demo into a real tool: when
    the plant's actual limits are known, they are entered here and the
    feasibility engine starts giving real answers. No code change, no release.
    """
    rule = db.get(ProcessCapability, capability_id)
    if rule is None:
        raise NotFoundError(f"No capability rule with id {capability_id}.")

    changes = payload.model_dump(exclude_unset=True)
    before = {name: getattr(rule, name) for name in changes}
    for name, value in changes.items():
        setattr(rule, name, value)

    if rule.min_size_mm >= rule.max_size_mm:
        raise InvalidInputError("Minimum size must be less than maximum size.")

    audit.record_field_changes(
        db, action=AuditAction.UPDATE, entity_type="process_capability",
        entity_id=rule.id, user=actor, before=before, after=changes,
    )
    db.commit()
    db.refresh(rule)
    return CapabilityResponse.model_validate(rule)
