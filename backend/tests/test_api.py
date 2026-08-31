"""API integration tests.

These check the HTTP layer: status codes, response shape, and - just as
importantly - that failures come back as clean JSON rather than a stack trace.
"""

import pytest


class TestSystemEndpoints:
    def test_health_reports_configuration(self, client):
        response = client.get("/api/v1/health")
        assert response.status_code == 200
        body = response.json()
        assert body["status"] == "ok"
        assert body["ai_mode"] in {"mock", "live"}

    def test_health_never_leaks_the_api_key(self, client):
        """A health endpoint is public. It must not expose secrets."""
        text = client.get("/api/v1/health").text.lower()
        assert "api_key" not in text and "secret" not in text

    def test_root_banner(self, client):
        assert client.get("/").status_code == 200

    def test_openapi_documents_every_endpoint(self, client):
        paths = client.get("/openapi.json").json()["paths"]
        assert "/api/v1/engineering/weight" in paths
        assert "/api/v1/costing/calculate" in paths


class TestWeightEndpoint:
    def test_calculates_from_a_known_grade(self, client):
        response = client.post(
            "/api/v1/engineering/weight",
            json={
                "shape": "round",
                "material_grade": "EN8",
                "diameter_mm": 28,
                "length_mm": 3000,
                "quantity_pieces": 100,
            },
        )
        assert response.status_code == 200
        body = response.json()
        assert body["kg_per_metre"] == pytest.approx(4.8337, abs=1e-3)
        assert body["total_weight_kg"] == pytest.approx(1450.1, abs=0.05)
        assert body["density_source"] == "reference table (EN8)"

    def test_explicit_density_overrides_the_grade_table(self, client):
        response = client.post(
            "/api/v1/engineering/weight",
            json={
                "shape": "round",
                "material_grade": "EN8",
                "density_g_per_cm3": 2.70,
                "diameter_mm": 28,
                "length_mm": 1000,
            },
        )
        assert response.status_code == 200
        assert response.json()["density_source"] == "supplied by caller"

    def test_unknown_grade_is_refused_not_guessed(self, client):
        """Silently substituting a similar grade would misprice the job."""
        response = client.post(
            "/api/v1/engineering/weight",
            json={
                "shape": "round",
                "material_grade": "SUPERSTEEL-9000",
                "diameter_mm": 28,
                "length_mm": 1000,
            },
        )
        assert response.status_code == 422
        assert response.json()["error"]["code"] == "invalid_input"
        assert "not in the reference table" in response.json()["error"]["message"]

    def test_density_source_must_be_given(self, client):
        response = client.post(
            "/api/v1/engineering/weight",
            json={"shape": "round", "diameter_mm": 28, "length_mm": 1000},
        )
        assert response.status_code == 422
        assert "material_grade" in response.json()["error"]["message"]

    def test_missing_shape_dimension_is_reported_clearly(self, client):
        response = client.post(
            "/api/v1/engineering/weight",
            json={"shape": "flat", "material_grade": "EN8", "width_mm": 50,
                  "length_mm": 1000},
        )
        assert response.status_code == 422
        assert "thickness_mm" in response.json()["error"]["message"]

    def test_materials_list_is_available_for_dropdowns(self, client):
        response = client.get("/api/v1/engineering/materials")
        assert response.status_code == 200
        codes = {m["code"] for m in response.json()}
        assert {"EN8", "EN19", "SS304"} <= codes


class TestCostingEndpoint:
    def test_happy_path_returns_a_full_breakdown(self, client):
        response = client.post(
            "/api/v1/costing/calculate",
            json={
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
            },
        )
        assert response.status_code == 200
        body = response.json()
        assert body["quotation_value"] == pytest.approx(591497.73, abs=0.01)
        assert body["gross_margin_percent"] == pytest.approx(16.33, abs=0.01)
        assert body["markup_on_cost_percent"] > body["gross_margin_percent"]
        assert body["assumptions"]

    def test_impossible_yield_is_rejected_with_a_readable_message(self, client):
        response = client.post(
            "/api/v1/costing/calculate",
            json={
                "finished_weight_kg": 100,
                "raw_material_rate_per_kg": 60,
                "process_yield_percent": 150,
            },
        )
        assert response.status_code == 422
        assert response.json()["error"]["code"] == "invalid_input"
        assert "100%" in response.json()["error"]["message"]

    def test_below_cost_pricing_is_flagged_in_warnings(self, client):
        response = client.post(
            "/api/v1/costing/calculate",
            json={
                "finished_weight_kg": 100,
                "raw_material_rate_per_kg": 60,
                "target_gross_margin_percent": 10,
                "discount_percent": 40,
            },
        )
        assert response.status_code == 200
        assert any("BELOW cost" in w for w in response.json()["warnings"])

    def test_wrong_type_returns_the_standard_error_shape(self, client):
        response = client.post(
            "/api/v1/costing/calculate",
            json={"finished_weight_kg": "not a number", "raw_material_rate_per_kg": 60},
        )
        assert response.status_code == 422
        error = response.json()["error"]
        assert error["code"] == "validation_error"
        assert error["details"]

    def test_missing_required_field_is_reported(self, client):
        response = client.post("/api/v1/costing/calculate", json={"finished_weight_kg": 100})
        assert response.status_code == 422
        assert any("raw_material_rate_per_kg" in d for d in response.json()["error"]["details"])


class TestErrorContract:
    """Every error, whatever its cause, uses one predictable shape."""

    @pytest.mark.parametrize(
        "path,payload",
        [
            ("/api/v1/costing/calculate", {"finished_weight_kg": -5,
                                           "raw_material_rate_per_kg": 60}),
            ("/api/v1/engineering/weight", {"shape": "round", "material_grade": "EN8",
                                            "diameter_mm": 0, "length_mm": 1000}),
        ],
    )
    def test_error_body_always_has_code_message_details(self, client, path, payload):
        body = client.post(path, json=payload).json()
        assert set(body["error"]) == {"code", "message", "details"}
        assert isinstance(body["error"]["message"], str)

    def test_no_stack_trace_reaches_the_client(self, client):
        body = client.post(
            "/api/v1/costing/calculate",
            json={"finished_weight_kg": 0, "raw_material_rate_per_kg": 60},
        ).text
        assert "Traceback" not in body and "File \"" not in body
