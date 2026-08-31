"""Quotation lifecycle: creation, approval, and conversion to an order.

Modules I, J and K. The commercial numbers all come from stored costings - this
module never recalculates a price, it assembles what the costing engine already
produced and manages who is allowed to sign it off.
"""

from __future__ import annotations

from datetime import date, datetime, timedelta, timezone
from decimal import Decimal

from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.errors import InvalidInputError, NotFoundError
from app.domain.approval_policy import ApprovalDecision, ApprovalPolicy, evaluate
from app.models import (
    Approval,
    ApprovalStatus,
    AuditAction,
    Costing,
    Order,
    OrderStatus,
    Quotation,
    QuotationItem,
    QuotationStatus,
    RFQ,
    RFQStatus,
    User,
)
from app.services import audit, costing_service
from app.services.numbering import next_order_number, next_quotation_number


def current_policy() -> ApprovalPolicy:
    """The approval thresholds currently in force."""
    settings = get_settings()
    return ApprovalPolicy(
        min_margin_percent=Decimal(str(settings.approval_min_margin_percent)),
        max_discount_percent=Decimal(str(settings.approval_max_discount_percent)),
        order_value_threshold=Decimal(str(settings.approval_order_value_threshold)),
        is_demo=settings.commercial_policy_is_demo,
    )


def describe_item(item) -> str:
    """A human-readable description of a bar, for the quotation line."""
    parts = []
    if item.material_grade:
        parts.append(item.material_grade)
    if item.shape:
        parts.append(f"{item.shape} bar")
    if item.surface_finish:
        parts.append(item.surface_finish)
    if item.heat_treatment:
        parts.append(item.heat_treatment)
    return " ".join(parts) or "Bright bar"


def describe_size(item) -> str:
    """The size, written the way the shape calls for."""
    if item.shape == "round" and item.diameter_mm:
        return f"Ø{item.diameter_mm:g} mm"
    if item.shape == "hex" and item.across_flats_mm:
        return f"AF {item.across_flats_mm:g} mm"
    if item.shape == "flat" and item.width_mm and item.thickness_mm:
        return f"{item.width_mm:g} x {item.thickness_mm:g} mm"
    if item.shape == "square" and (item.width_mm or item.thickness_mm):
        return f"{(item.width_mm or item.thickness_mm):g} mm sq"
    for value in (item.diameter_mm, item.across_flats_mm, item.width_mm):
        if value:
            return f"{value:g} mm"
    return "-"


def create_from_rfq(
    db: Session,
    rfq: RFQ,
    *,
    user: User | None,
    delivery_terms: str | None = None,
    payment_terms: str | None = None,
    freight_terms: str | None = None,
    notes: str | None = None,
    validity_days: int | None = None,
) -> tuple[Quotation, ApprovalDecision]:
    """Build a quotation from the stored costings of an enquiry.

    Every line must already be costed. Quoting an uncosted line would mean
    inventing a price, which is the one thing this system exists to prevent.
    """
    if rfq.customer_id is None:
        raise InvalidInputError(
            "This enquiry has no customer, so a quotation cannot be addressed. "
            "Link a customer first."
        )
    if not rfq.items:
        raise InvalidInputError("This enquiry has no specification lines to quote.")

    settings = get_settings()
    today = date.today()
    quotation = Quotation(
        quotation_number=next_quotation_number(db, today),
        rfq_id=rfq.id,
        customer_id=rfq.customer_id,
        status=QuotationStatus.DRAFT,
        quotation_date=today,
        valid_until=today + timedelta(days=validity_days or settings.quotation_validity_days),
        delivery_terms=delivery_terms,
        payment_terms=payment_terms or (rfq.customer.payment_terms if rfq.customer else None),
        freight_terms=freight_terms,
        notes=notes,
        created_by_id=user.id if user else None,
    )
    db.add(quotation)
    db.flush()

    subtotal = Decimal("0")
    tax_total = Decimal("0")
    cost_total = Decimal("0")

    for index, item in enumerate(rfq.items, start=1):
        costing: Costing | None = costing_service.latest_costing_for(db, item.id)
        if costing is None:
            raise InvalidInputError(
                f"Line {index} has not been costed yet. Run costing for every line "
                "before creating a quotation."
            )

        db.add(
            QuotationItem(
                quotation_id=quotation.id,
                rfq_item_id=item.id,
                line_number=index,
                description=describe_item(item),
                material_grade=item.material_grade,
                size_description=describe_size(item),
                tolerance=item.tolerance,
                length_mm=item.length_mm,
                quantity_kg=costing.finished_weight_kg,
                rate_per_kg=costing.selling_rate_per_kg,
                amount=costing.net_selling_price,
            )
        )
        subtotal += Decimal(costing.net_selling_price)
        tax_total += Decimal(costing.tax_amount)
        cost_total += Decimal(costing.total_cost)

    quotation.subtotal = subtotal
    quotation.tax_amount = tax_total
    quotation.total_value = subtotal + tax_total
    quotation.total_cost = cost_total
    quotation.gross_margin_percent = (
        ((subtotal - cost_total) / subtotal * 100).quantize(Decimal("0.01"))
        if subtotal > 0
        else Decimal("0")
    )

    # Highest discount used on any line decides the discount rule.
    max_discount = max(
        (
            Decimal(costing_service.latest_costing_for(db, item.id).discount_percent)
            for item in rfq.items
            if costing_service.latest_costing_for(db, item.id)
        ),
        default=Decimal("0"),
    )

    decision = evaluate(
        current_policy(),
        gross_margin_percent=quotation.gross_margin_percent,
        discount_percent=max_discount,
        order_value=quotation.total_value,
    )

    if decision.approval_required:
        quotation.status = QuotationStatus.PENDING_APPROVAL
        db.add(
            Approval(
                entity_type="quotation",
                entity_id=quotation.id,
                status=ApprovalStatus.PENDING,
                reason=decision.summary,
                trigger_rule=",".join(decision.triggered_rules),
                previous_price=quotation.total_value,
                margin_percent=quotation.gross_margin_percent,
                requested_by_id=user.id if user else None,
            )
        )
        audit.record(
            db, action=AuditAction.APPROVAL_REQUESTED, entity_type="quotation",
            entity_id=quotation.id, user=user, summary=decision.summary,
        )

    if rfq.status is RFQStatus.READY_FOR_COSTING:
        rfq.status = RFQStatus.QUOTED

    audit.record(
        db, action=AuditAction.CREATE, entity_type="quotation", entity_id=quotation.id,
        user=user,
        summary=(
            f"Created {quotation.quotation_number} for {rfq.rfq_number}, value "
            f"{quotation.total_value}, margin {quotation.gross_margin_percent}%"
        ),
    )
    db.flush()
    return quotation, decision


def approve(
    db: Session, quotation: Quotation, *, user: User, notes: str | None, approved_price: Decimal | None
) -> Quotation:
    """Record a management decision to approve a quotation.

    Nothing here is automatic. A quotation reaches 'approved' only because a
    person with the management role pressed a button, and their name and the
    time are stored against it.
    """
    if quotation.status in (QuotationStatus.APPROVED, QuotationStatus.ACCEPTED):
        raise InvalidInputError(f"{quotation.quotation_number} is already approved.")
    if quotation.status is QuotationStatus.REJECTED:
        raise InvalidInputError(
            f"{quotation.quotation_number} was rejected. Create a revised quotation instead."
        )

    previous_value = quotation.total_value
    if approved_price is not None and approved_price != previous_value:
        quotation.total_value = approved_price
        audit.record(
            db, action=AuditAction.MARGIN_CHANGED, entity_type="quotation",
            entity_id=quotation.id, user=user, field_name="total_value",
            old_value=previous_value, new_value=approved_price,
            summary="Value changed at approval",
        )

    quotation.status = QuotationStatus.APPROVED
    quotation.approved_by_id = user.id
    quotation.approved_at = datetime.now(timezone.utc)

    pending = [
        a
        for a in db.query(Approval).filter(
            Approval.entity_type == "quotation",
            Approval.entity_id == quotation.id,
            Approval.status == ApprovalStatus.PENDING,
        )
    ]
    for approval in pending:
        approval.status = ApprovalStatus.APPROVED
        approval.approver_id = user.id
        approval.decided_at = datetime.now(timezone.utc)
        approval.decision_notes = notes
        approval.approved_price = quotation.total_value

    audit.record(
        db, action=AuditAction.APPROVED, entity_type="quotation", entity_id=quotation.id,
        user=user, summary=f"Approved {quotation.quotation_number}" + (f": {notes}" if notes else ""),
    )
    db.flush()
    return quotation


def reject(db: Session, quotation: Quotation, *, user: User, notes: str | None) -> Quotation:
    """Record a management decision to reject a quotation."""
    if quotation.status is QuotationStatus.ACCEPTED:
        raise InvalidInputError("An accepted quotation cannot be rejected.")

    quotation.status = QuotationStatus.REJECTED
    for approval in db.query(Approval).filter(
        Approval.entity_type == "quotation",
        Approval.entity_id == quotation.id,
        Approval.status == ApprovalStatus.PENDING,
    ):
        approval.status = ApprovalStatus.REJECTED
        approval.approver_id = user.id
        approval.decided_at = datetime.now(timezone.utc)
        approval.decision_notes = notes

    audit.record(
        db, action=AuditAction.REJECTED, entity_type="quotation", entity_id=quotation.id,
        user=user, summary=f"Rejected {quotation.quotation_number}" + (f": {notes}" if notes else ""),
    )
    db.flush()
    return quotation


def mark_sent(db: Session, quotation: Quotation, user: User) -> Quotation:
    """Record that a person sent the quotation to the customer.

    RaiseIQ never sends anything by itself. This only records that a human did.
    """
    if quotation.status not in (QuotationStatus.APPROVED, QuotationStatus.SENT):
        raise InvalidInputError(
            f"{quotation.quotation_number} must be approved before it is sent."
        )
    quotation.status = QuotationStatus.SENT
    quotation.sent_at = datetime.now(timezone.utc)
    audit.record(
        db, action=AuditAction.STATUS_CHANGE, entity_type="quotation", entity_id=quotation.id,
        user=user, field_name="status", new_value="sent",
        summary=f"{user.full_name} recorded that the quotation was sent",
    )
    db.flush()
    return quotation


def convert_to_order(
    db: Session,
    quotation: Quotation,
    *,
    user: User,
    customer_po_number: str | None,
    required_delivery_date: date | None,
    notes: str | None,
) -> Order:
    """Turn an accepted quotation into a confirmed order (Module K)."""
    if quotation.status not in (
        QuotationStatus.APPROVED,
        QuotationStatus.SENT,
        QuotationStatus.ACCEPTED,
    ):
        raise InvalidInputError(
            f"{quotation.quotation_number} is '{quotation.status.value}'. Only an "
            "approved, sent or accepted quotation can become an order."
        )

    existing = db.query(Order).filter(Order.quotation_id == quotation.id).first()
    if existing:
        raise InvalidInputError(
            f"{quotation.quotation_number} has already been converted to order "
            f"{existing.order_number}."
        )

    order = Order(
        order_number=next_order_number(db),
        quotation_id=quotation.id,
        customer_id=quotation.customer_id,
        customer_po_number=customer_po_number,
        order_date=date.today(),
        required_delivery_date=required_delivery_date,
        order_value=quotation.total_value,
        status=OrderStatus.CONFIRMED,
        notes=notes,
        created_by_id=user.id,
    )
    db.add(order)
    db.flush()

    quotation.status = QuotationStatus.ACCEPTED
    if quotation.rfq is not None and quotation.rfq.status is RFQStatus.QUOTED:
        quotation.rfq.status = RFQStatus.WON

    audit.record(
        db, action=AuditAction.ORDER_CONVERSION, entity_type="order", entity_id=order.id,
        user=user,
        summary=(
            f"Created {order.order_number} from {quotation.quotation_number}, "
            f"value {order.order_value}"
        ),
    )
    db.flush()
    return order


def get_quotation(db: Session, quotation_id: int) -> Quotation:
    quotation = db.get(Quotation, quotation_id)
    if quotation is None:
        raise NotFoundError(f"No quotation with id {quotation_id}.")
    return quotation
