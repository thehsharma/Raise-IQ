"""Request and response models for the costing endpoint.

Business rules are NOT duplicated here. Pydantic checks that the message is
well-formed (right fields, right types); the costing engine remains the single
source of truth for what is commercially valid. Keeping the rules in one place
means they cannot drift apart.
"""

from __future__ import annotations

from pydantic import BaseModel, ConfigDict, Field


class CostingRequest(BaseModel):
    """Commercial inputs for one costing calculation."""

    model_config = ConfigDict(
        json_schema_extra={
            "example": {
                "finished_weight_kg": 5000,
                "process_yield_percent": 92,
                "raw_material_rate_per_kg": 62,
                "process_rate_per_kg": 8,
                "setup_cost": 5000,
                "testing_cost": 2500,
                "packaging_cost": 3000,
                "freight_cost": 12000,
                "overhead_percent": 5,
                "target_gross_margin_percent": 18,
                "discount_percent": 2,
                "tax_percent": 18,
            }
        }
    )

    finished_weight_kg: float = Field(description="Finished weight to be supplied, in kg.")
    raw_material_rate_per_kg: float = Field(description="Purchase rate of the input bar, per kg.")
    process_yield_percent: float = Field(
        default=100, description="Finished weight as a percentage of input weight."
    )
    process_rate_per_kg: float = Field(
        default=0, description="Conversion charge per finished kg."
    )
    setup_cost: float = Field(default=0, description="One-off setup cost for the order.")
    machine_conversion_cost: float = Field(default=0)
    subcontract_cost: float = Field(default=0)
    testing_cost: float = Field(default=0)
    packaging_cost: float = Field(default=0)
    freight_cost: float = Field(default=0)
    overhead_percent: float = Field(default=0, description="Percentage applied to direct cost.")
    target_gross_margin_percent: float = Field(
        default=0, description="GROSS MARGIN on selling price - not a markup on cost."
    )
    discount_percent: float = Field(default=0, description="Discount off the list price.")
    tax_percent: float = Field(default=0, description="Tax applied after discount, e.g. GST.")


class CostingResponse(BaseModel):
    """The full commercial breakdown.

    Money is calculated server-side with ``Decimal`` and rounded to 2 decimals
    before it is placed in this response, so what you see is what the cost
    sheet prints.
    """

    # Quantities
    finished_weight_kg: float
    raw_material_required_kg: float

    # Costs
    raw_material_cost: float
    process_cost: float
    other_cost: float
    direct_cost: float
    overhead_amount: float
    total_cost: float
    cost_per_kg: float

    # Price
    list_price: float
    discount_amount: float
    net_selling_price: float
    selling_rate_per_kg: float

    # Profitability - both measures, so they can never be confused
    gross_profit: float
    gross_margin_percent: float
    markup_on_cost_percent: float

    # Tax and customer-facing value
    tax_amount: float
    quotation_value: float

    warnings: list[str]
    assumptions: list[str]
