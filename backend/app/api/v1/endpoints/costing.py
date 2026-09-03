"""Costing endpoints - deterministic commercial calculation (Module H)."""

from __future__ import annotations

from fastapi import APIRouter

from app.domain.costing import CostingInput, calculate_costing
from app.schemas.costing import CostingRequest, CostingResponse

router = APIRouter(prefix="/costing", tags=["costing"])


@router.post(
    "/calculate",
    response_model=CostingResponse,
    summary="Calculate costing, price and margin",
)
def calculate(payload: CostingRequest) -> CostingResponse:
    """Run a full costing.

    This endpoint is pure arithmetic - no AI is involved anywhere in it. The
    same inputs always produce the same output, which is what makes a price
    defensible to a customer.
    """
    inputs = CostingInput.from_raw(**payload.model_dump())
    result = calculate_costing(inputs)

    return CostingResponse(
        finished_weight_kg=float(result.finished_weight_kg),
        raw_material_required_kg=float(result.raw_material_required_kg),
        raw_material_cost=float(result.raw_material_cost),
        process_cost=float(result.process_cost),
        other_cost=float(result.other_cost),
        direct_cost=float(result.direct_cost),
        overhead_amount=float(result.overhead_amount),
        total_cost=float(result.total_cost),
        cost_per_kg=float(result.cost_per_kg),
        list_price=float(result.list_price),
        discount_amount=float(result.discount_amount),
        net_selling_price=float(result.net_selling_price),
        selling_rate_per_kg=float(result.selling_rate_per_kg),
        gross_profit=float(result.gross_profit),
        gross_margin_percent=float(result.gross_margin_percent),
        markup_on_cost_percent=float(result.markup_on_cost_percent),
        tax_amount=float(result.tax_amount),
        quotation_value=float(result.quotation_value),
        warnings=result.warnings,
        assumptions=result.assumptions,
    )
