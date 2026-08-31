"""Tests for the feasibility engine (Module F) and inventory (Module M)."""

from datetime import date, timedelta

import pytest

from app.domain.feasibility import (
    CapabilityRule,
    FeasibilityRequest,
    check_feasibility,
    parse_tolerance_grade,
)
from app.models.enums import FeasibilityVerdict

ROUND_RULE = CapabilityRule(
    shape="round",
    min_size_mm=8.0,
    max_size_mm=120.0,
    min_length_mm=1000.0,
    max_length_mm=6500.0,
    tolerance_grades=("h9", "h10", "h11"),
    available_processes=("drawing", "peeling", "cutting"),
    supported_families=("carbon_steel", "alloy_steel"),
    standard_lead_time_days=21,
    is_demo_data=True,
)


def request_for(**overrides) -> FeasibilityRequest:
    base = {
        "shape": "round",
        "size_mm": 28.0,
        "length_mm": 3000.0,
        "tolerance": "h9",
        "material_grade": "EN8",
        "material_family": "carbon_steel",
        "material_is_known": True,
    }
    base.update(overrides)
    return FeasibilityRequest(**base)


class TestVerdicts:
    def test_a_normal_job_is_feasible(self):
        result = check_feasibility(request_for(), [ROUND_RULE])
        assert result.verdict is FeasibilityVerdict.FEASIBLE
        assert result.is_quotable is True

    def test_oversize_is_not_feasible(self):
        result = check_feasibility(request_for(size_mm=200), [ROUND_RULE])
        assert result.verdict is FeasibilityVerdict.NOT_FEASIBLE
        assert result.is_quotable is False
        assert "exceeds the maximum" in result.reasons[0]

    def test_undersize_is_not_feasible(self):
        result = check_feasibility(request_for(size_mm=4), [ROUND_RULE])
        assert result.verdict is FeasibilityVerdict.NOT_FEASIBLE

    def test_unsupported_shape_is_not_feasible(self):
        result = check_feasibility(request_for(shape="octagon"), [ROUND_RULE])
        assert result.verdict is FeasibilityVerdict.NOT_FEASIBLE
        assert "No manufacturing capability is configured" in result.reasons[0]

    def test_tighter_tolerance_needs_management(self):
        """h7 is tighter than h9. Lower ISO number means tighter."""
        result = check_feasibility(request_for(tolerance="h7"), [ROUND_RULE])
        assert result.verdict is FeasibilityVerdict.MANAGEMENT_REVIEW_REQUIRED

    def test_looser_tolerance_is_fine(self):
        assert (
            check_feasibility(request_for(tolerance="h11"), [ROUND_RULE]).verdict
            is FeasibilityVerdict.FEASIBLE
        )

    def test_unknown_grade_goes_to_management_not_a_substitution(self):
        result = check_feasibility(
            request_for(material_grade="SAE1040", material_is_known=False, material_family=None),
            [ROUND_RULE],
        )
        assert result.verdict is FeasibilityVerdict.MANAGEMENT_REVIEW_REQUIRED
        assert any("NOT been treated as equivalent" in r for r in result.reasons)

    def test_unsupported_material_family_needs_management(self):
        result = check_feasibility(
            request_for(material_grade="SS304", material_family="stainless_steel"), [ROUND_RULE]
        )
        assert result.verdict is FeasibilityVerdict.MANAGEMENT_REVIEW_REQUIRED

    def test_short_length_is_a_condition_not_a_refusal(self):
        """A short bar just needs cutting - that is a cost, not an impossibility."""
        result = check_feasibility(request_for(length_mm=500), [ROUND_RULE])
        assert result.verdict is FeasibilityVerdict.FEASIBLE_WITH_CONDITIONS
        assert result.is_quotable is True

    def test_over_length_is_not_feasible(self):
        assert (
            check_feasibility(request_for(length_mm=9000), [ROUND_RULE]).verdict
            is FeasibilityVerdict.NOT_FEASIBLE
        )

    def test_rush_delivery_needs_management(self):
        result = check_feasibility(
            request_for(requested_delivery_date=date.today() + timedelta(days=3)), [ROUND_RULE]
        )
        assert result.verdict is FeasibilityVerdict.MANAGEMENT_REVIEW_REQUIRED

    def test_comfortable_delivery_date_passes(self):
        assert (
            check_feasibility(
                request_for(requested_delivery_date=date.today() + timedelta(days=45)),
                [ROUND_RULE],
            ).verdict
            is FeasibilityVerdict.FEASIBLE
        )

    def test_worst_verdict_wins_when_several_checks_fail(self):
        """A management-review item and a hard no together must be a hard no."""
        result = check_feasibility(request_for(size_mm=500, tolerance="h7"), [ROUND_RULE])
        assert result.verdict is FeasibilityVerdict.NOT_FEASIBLE


class TestMissingInformation:
    def test_no_shape_stops_the_assessment(self):
        result = check_feasibility(request_for(shape=None), [ROUND_RULE])
        assert result.verdict is FeasibilityVerdict.MANAGEMENT_REVIEW_REQUIRED
        assert "Confirm the bar shape" in result.required_actions[0]

    def test_no_tolerance_is_a_condition_with_a_stated_assumption(self):
        result = check_feasibility(request_for(tolerance=None), [ROUND_RULE])
        assert result.verdict is FeasibilityVerdict.FEASIBLE_WITH_CONDITIONS
        assert any("standard commercial tolerance" in a for a in result.assumptions)

    def test_missing_size_needs_management(self):
        assert (
            check_feasibility(request_for(size_mm=None), [ROUND_RULE]).verdict
            is FeasibilityVerdict.MANAGEMENT_REVIEW_REQUIRED
        )


class TestTransparency:
    def test_demo_capability_data_is_declared(self):
        """A verdict built on placeholder limits must say so."""
        result = check_feasibility(request_for(), [ROUND_RULE])
        assert any("PLACEHOLDER capability data" in w for w in result.warnings)

    def test_every_check_is_reported_not_just_the_verdict(self):
        result = check_feasibility(request_for(), [ROUND_RULE])
        names = {c.name for c in result.checks}
        assert {"shape_supported", "size_within_limits", "tolerance_achievable"} <= names

    def test_failures_come_with_something_to_do_about_them(self):
        result = check_feasibility(request_for(size_mm=500), [ROUND_RULE])
        assert result.required_actions

    def test_subcontracted_testing_becomes_a_condition_and_an_action(self):
        result = check_feasibility(
            request_for(testing_requirements="ultrasonic testing"), [ROUND_RULE]
        )
        assert result.verdict is FeasibilityVerdict.FEASIBLE_WITH_CONDITIONS
        assert any("subcontract" in a.lower() for a in result.required_actions)


class TestToleranceParsing:
    @pytest.mark.parametrize("text,expected", [("h9", ("h", 9)), ("H11", ("h", 11)), ("k7", ("k", 7))])
    def test_valid_grades(self, text, expected):
        assert parse_tolerance_grade(text) == expected

    @pytest.mark.parametrize("text", ["", None, "+/-0.05", "tight"])
    def test_invalid_grades_return_none(self, text):
        assert parse_tolerance_grade(text) is None


class TestInventoryAPI:
    def test_availability_reports_a_shortage(self, client, stock, costing_user, auth_headers):
        response = client.get(
            "/api/v1/inventory/availability",
            headers=auth_headers(costing_user),
            params={"material_code": "EN8", "shape": "round", "size_mm": 30, "required_kg": 20000},
        )
        assert response.status_code == 200
        body = response.json()
        assert body["purchase_required"] is True
        assert body["shortage_kg"] > 0

    def test_reserved_stock_is_excluded_from_usable(self, client, stock, costing_user, auth_headers):
        """Counting reserved metal is how a plant double-commits the same bar."""
        body = client.get(
            "/api/v1/inventory/availability",
            headers=auth_headers(costing_user),
            params={"material_code": "EN8", "shape": "round", "size_mm": 30, "required_kg": 100},
        ).json()
        assert body["available_kg"] == 8200.0
        assert body["reserved_kg"] == 1200.0
        assert body["usable_kg"] == 7000.0

    def test_no_matching_stock_means_buy_everything(self, client, stock, costing_user, auth_headers):
        body = client.get(
            "/api/v1/inventory/availability",
            headers=auth_headers(costing_user),
            params={"material_code": "EN31", "shape": "round", "required_kg": 500},
        ).json()
        assert body["shortage_kg"] == 500.0
        assert "must be purchased" in body["note"]

    def test_reserving_more_than_usable_is_refused(self, client, stock, costing_user, auth_headers):
        item_id = stock[0].id
        response = client.post(
            f"/api/v1/inventory/{item_id}/reserve",
            headers=auth_headers(costing_user),
            json={"weight_kg": 99999},
        )
        assert response.status_code == 422
        assert "only" in response.json()["error"]["message"]

    def test_reserve_then_release(self, client, stock, costing_user, auth_headers):
        headers = auth_headers(costing_user)
        item_id = stock[1].id
        reserved = client.post(
            f"/api/v1/inventory/{item_id}/reserve", headers=headers, json={"weight_kg": 1000}
        ).json()
        assert reserved["reserved_weight_kg"] == 1000.0
        assert reserved["usable_weight_kg"] == 4400.0

        released = client.post(
            f"/api/v1/inventory/{item_id}/release", headers=headers, json={"weight_kg": 1000}
        ).json()
        assert released["reserved_weight_kg"] == 0.0

    def test_sales_role_cannot_edit_stock(self, client, stock, sales_user, auth_headers):
        response = client.post(
            f"/api/v1/inventory/{stock[0].id}/reserve",
            headers=auth_headers(sales_user),
            json={"weight_kg": 10},
        )
        assert response.status_code == 403


class TestCapabilityAdministration:
    def test_capabilities_declare_whether_they_are_demo_data(
        self, client, capabilities, admin_user, auth_headers
    ):
        rows = client.get("/api/v1/capabilities", headers=auth_headers(admin_user)).json()
        assert all(r["is_demo_data"] for r in rows)

    def test_admin_can_correct_a_limit_without_a_code_change(
        self, client, capabilities, admin_user, auth_headers
    ):
        """This is what turns the demo into a real tool."""
        target = next(r for r in capabilities if r.shape == "round")
        response = client.patch(
            f"/api/v1/capabilities/{target.id}",
            headers=auth_headers(admin_user),
            json={"max_size_mm": 160.0, "is_demo_data": False},
        )
        assert response.status_code == 200
        assert response.json()["max_size_mm"] == 160.0
        assert response.json()["is_demo_data"] is False

    def test_impossible_limits_are_refused(self, client, capabilities, admin_user, auth_headers):
        target = capabilities[0]
        response = client.patch(
            f"/api/v1/capabilities/{target.id}",
            headers=auth_headers(admin_user),
            json={"min_size_mm": 500.0},
        )
        assert response.status_code == 422

    def test_non_admin_cannot_change_plant_capability(
        self, client, capabilities, costing_user, auth_headers
    ):
        response = client.patch(
            f"/api/v1/capabilities/{capabilities[0].id}",
            headers=auth_headers(costing_user),
            json={"max_size_mm": 999.0},
        )
        assert response.status_code == 403


class TestFeasibilityEndpoint:
    @pytest.fixture
    def reviewed_rfq(self, client, sales_user, auth_headers):
        headers = auth_headers(sales_user)
        rfq = client.post(
            "/api/v1/rfqs",
            headers=headers,
            json={
                "raw_text": "EN8 round bar 28mm dia x 3 mtr h9, 5 MT",
                "items": [
                    {
                        "material_grade": "EN8",
                        "shape": "round",
                        "diameter_mm": 28,
                        "length_mm": 3000,
                        "tolerance": "h9",
                        "quantity": 5,
                        "quantity_unit": "mt",
                    }
                ],
            },
        ).json()
        return rfq

    def test_endpoint_returns_a_verdict_per_line(
        self, client, capabilities, stock, reviewed_rfq, costing_user, auth_headers
    ):
        response = client.post(
            f"/api/v1/rfqs/{reviewed_rfq['id']}/feasibility",
            headers=auth_headers(costing_user),
        )
        assert response.status_code == 200
        body = response.json()
        assert len(body) == 1
        assert body[0]["verdict"] == "feasible"
        assert body[0]["inventory"]["required_kg"] == 5000.0

    def test_stock_shortage_is_a_warning_not_a_refusal(
        self, client, capabilities, stock, reviewed_rfq, costing_user, auth_headers
    ):
        """Being out of stock changes how a job is planned, not whether it is possible."""
        body = client.post(
            f"/api/v1/rfqs/{reviewed_rfq['id']}/feasibility",
            headers=auth_headers(costing_user),
        ).json()[0]
        assert body["is_quotable"] is True
        assert body["inventory"]["purchase_required"] is False

    def test_enquiry_without_items_gives_a_helpful_error(
        self, client, capabilities, sales_user, auth_headers
    ):
        rfq = client.post(
            "/api/v1/rfqs", headers=auth_headers(sales_user), json={"raw_text": "hello"}
        ).json()
        response = client.post(
            f"/api/v1/rfqs/{rfq['id']}/feasibility", headers=auth_headers(sales_user)
        )
        assert response.status_code == 422
        assert "no specification lines" in response.json()["error"]["message"]
