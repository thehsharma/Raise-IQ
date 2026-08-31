"""The complete business flow, end to end.

This is the test that matters most. It walks the exact demo journey:

    log in -> create an enquiry -> AI extraction -> human review ->
    feasibility -> costing -> management approval -> quotation PDF ->
    order -> production job card

If this passes, the product works. Everything else is detail.
"""

import pytest

ENQUIRY = (
    "Subject: Enquiry for bright bar\\n\\n"
    "Please quote EN8 round bar 28mm dia x 3 mtr, h9 tolerance, 5 MT, "
    "bright finish, EN 10204 3.1 certificate, delivery in 30 days to Faridabad."
)


@pytest.fixture
def people(sales_user, costing_user, management_user, production_user, auth_headers):
    return {
        "sales": auth_headers(sales_user),
        "costing": auth_headers(costing_user),
        "management": auth_headers(management_user),
        "production": auth_headers(production_user),
    }


@pytest.fixture
def production_user(db):
    from app.models import UserRole
    from tests.conftest import _make_user

    return _make_user(db, "production@example.com", UserRole.PRODUCTION, "Demo Production")


class TestCompleteFlow:
    def test_enquiry_to_job_card(self, client, db, master_data, people):
        # --- Step 1: a customer record ------------------------------------
        customer = client.post(
            "/api/v1/customers",
            headers=people["sales"],
            json={
                "company_name": "DEMO Auto Components",
                "contact_person": "Purchase Head",
                "billing_address": "Plot 00, Faridabad (DEMO)",
                "payment_terms": "30 days from invoice",
            },
        ).json()

        # --- Step 2: the enquiry arrives ----------------------------------
        rfq = client.post(
            "/api/v1/rfqs",
            headers=people["sales"],
            json={
                "customer_id": customer["id"],
                "source_type": "email",
                "raw_text": ENQUIRY,
            },
        ).json()
        assert rfq["status"] == "draft"

        # --- Step 3: AI reads it ------------------------------------------
        extracted = client.post(
            f"/api/v1/rfqs/{rfq['id']}/extract", headers=people["sales"]
        ).json()
        assert extracted["status"] == "needs_review", "must stop for a human"

        fields = extracted["latest_extraction"]["fields"]
        values = {f["field_name"]: f["extracted_value"] for f in fields}
        assert values["material_grade"] == "EN8"
        assert float(values["diameter_mm"]) == 28.0
        assert float(values["length_mm"]) == 3000.0
        assert values["tolerance"] == "h9"

        # --- Step 4: a person confirms it ---------------------------------
        reviewed = client.patch(
            f"/api/v1/rfqs/{rfq['id']}/review",
            headers=people["sales"],
            json={
                "field_reviews": [
                    {"field_id": f["id"], "validation_status": "confirmed"}
                    for f in fields
                    if f["extracted_value"]
                ],
                "apply_to_items": True,
                "mark_ready_for_costing": True,
            },
        ).json()
        assert reviewed["status"] == "ready_for_costing"
        item = reviewed["items"][0]
        assert item["material_grade"] == "EN8"
        assert item["quantity_kg"] == 5000.0  # 5 MT, converted by tested code

        # --- Step 5: can the plant make it? -------------------------------
        feasibility = client.post(
            f"/api/v1/rfqs/{rfq['id']}/feasibility", headers=people["costing"]
        ).json()[0]
        assert feasibility["verdict"] == "feasible"
        assert feasibility["is_quotable"] is True

        # --- Step 6: what does it cost? -----------------------------------
        costing = client.post(
            f"/api/v1/rfqs/{rfq['id']}/costing",
            headers=people["costing"],
            json={
                "process_yield_percent": 92,
                "process_rate_per_kg": 8,
                "setup_cost": 5000,
                "testing_cost": 2500,
                "packaging_cost": 3000,
                "freight_cost": 12000,
                "overhead_percent": 5,
                "target_gross_margin_percent": 18,
                "tax_percent": 18,
            },
        ).json()

        line = costing["lines"][0]
        assert line["finished_weight_kg"] == 5000.0
        assert line["raw_material_required_kg"] == pytest.approx(5434.783, abs=0.01)
        assert line["gross_margin_percent"] == pytest.approx(18.0, abs=0.05)
        assert line["markup_on_cost_percent"] > line["gross_margin_percent"]
        # Above the demo approval threshold, so it must stop for management.
        assert costing["approval_required"] is True

        # --- Step 7: the quotation ----------------------------------------
        quotation = client.post(
            "/api/v1/quotations",
            headers=people["costing"],
            json={
                "rfq_id": rfq["id"],
                "delivery_terms": "30 days from order confirmation",
                "freight_terms": "Ex-works",
            },
        ).json()
        assert quotation["status"] == "pending_approval"
        assert quotation["approval_required"] is True
        assert quotation["approval_reasons"]
        assert len(quotation["items"]) == 1

        # --- Step 8: costing cannot approve its own work ------------------
        refused = client.post(
            f"/api/v1/quotations/{quotation['id']}/approve",
            headers=people["costing"],
            json={"notes": "looks fine to me"},
        )
        assert refused.status_code == 403

        # --- Step 9: management approves ----------------------------------
        approved = client.post(
            f"/api/v1/quotations/{quotation['id']}/approve",
            headers=people["management"],
            json={"notes": "Approved - strategic customer."},
        ).json()
        assert approved["status"] == "approved"
        assert approved["approved_by_name"] == "Demo Management"
        assert approved["approved_at"] is not None

        # --- Step 10: the PDF ---------------------------------------------
        pdf_response = client.get(
            f"/api/v1/quotations/{quotation['id']}/pdf", headers=people["sales"]
        )
        assert pdf_response.status_code == 200
        assert pdf_response.headers["content-type"] == "application/pdf"
        assert pdf_response.content.startswith(b"%PDF")
        assert len(pdf_response.content) > 2000

        # --- Step 11: the customer accepts; it becomes an order -----------
        order = client.post(
            f"/api/v1/quotations/{quotation['id']}/convert-to-order",
            headers=people["sales"],
            json={"customer_po_number": "PO-DEMO-001"},
        ).json()
        assert order["order_number"].startswith("SO-")
        assert order["customer_po_number"] == "PO-DEMO-001"

        # The enquiry is now won.
        assert client.get(
            f"/api/v1/rfqs/{rfq['id']}", headers=people["sales"]
        ).json()["status"] == "won"

        # --- Step 12: the job card ----------------------------------------
        job = client.post(
            f"/api/v1/orders/{order['id']}/job-card",
            headers=people["production"],
            json={
                "process_yield_percent": 92,
                "assigned_machine": "DEMO Draw Bench 1",
                "planned_start": "2026-09-01",
            },
        ).json()
        assert job["job_number"].startswith("JC-")
        assert job["planned_output_kg"] == 5000.0
        # Input must exceed output by the process loss.
        assert job["planned_input_kg"] == pytest.approx(5434.783, abs=0.01)

        job_pdf = client.get(f"/api/v1/jobs/{job['id']}/pdf", headers=people["production"])
        assert job_pdf.status_code == 200
        assert job_pdf.content.startswith(b"%PDF")

        # --- Step 13: the audit trail reconstructs the whole story --------
        history = client.get(
            f"/api/v1/rfqs/{rfq['id']}/audit", headers=people["sales"]
        ).json()
        actions = {entry["action"] for entry in history}
        assert {"create", "ai_extraction", "status_change"} <= actions


class TestCommercialGuards:
    def test_quoting_an_uncosted_enquiry_is_refused(
        self, client, master_data, people, sales_user, auth_headers
    ):
        """Quoting without a costing would mean inventing a price."""
        customer = client.post(
            "/api/v1/customers", headers=people["sales"], json={"company_name": "DEMO Co"}
        ).json()
        rfq = client.post(
            "/api/v1/rfqs",
            headers=people["sales"],
            json={
                "customer_id": customer["id"],
                "raw_text": ENQUIRY,
                "items": [{"material_grade": "EN8", "shape": "round", "diameter_mm": 28,
                           "length_mm": 3000, "quantity": 5, "quantity_unit": "mt"}],
            },
        ).json()

        response = client.post(
            "/api/v1/quotations", headers=people["costing"], json={"rfq_id": rfq["id"]}
        )
        assert response.status_code == 422
        assert "not been costed" in response.json()["error"]["message"]

    def test_quoting_without_a_customer_is_refused(self, client, master_data, people):
        rfq = client.post(
            "/api/v1/rfqs",
            headers=people["sales"],
            json={"raw_text": ENQUIRY,
                  "items": [{"material_grade": "EN8", "shape": "round", "diameter_mm": 28,
                             "length_mm": 3000, "quantity": 5, "quantity_unit": "mt"}]},
        ).json()
        client.post(
            f"/api/v1/rfqs/{rfq['id']}/costing",
            headers=people["costing"],
            json={"target_gross_margin_percent": 18},
        )
        response = client.post(
            "/api/v1/quotations", headers=people["costing"], json={"rfq_id": rfq["id"]}
        )
        assert response.status_code == 422
        assert "no customer" in response.json()["error"]["message"]

    def test_costing_without_a_configured_rate_is_refused(self, client, capabilities, people):
        """Better to stop than to quote against a rate that does not exist."""
        rfq = client.post(
            "/api/v1/rfqs",
            headers=people["sales"],
            json={"raw_text": "test",
                  "items": [{"material_grade": "EN8", "shape": "round", "diameter_mm": 28,
                             "length_mm": 3000, "quantity": 5, "quantity_unit": "mt"}]},
        ).json()
        response = client.post(
            f"/api/v1/rfqs/{rfq['id']}/costing",
            headers=people["costing"],
            json={"target_gross_margin_percent": 18},
        )
        assert response.status_code == 422
        assert "No purchase rate is configured" in response.json()["error"]["message"]

    def test_unapproved_quotation_cannot_become_an_order(self, client, master_data, people):
        customer = client.post(
            "/api/v1/customers", headers=people["sales"], json={"company_name": "DEMO Co 2"}
        ).json()
        rfq = client.post(
            "/api/v1/rfqs",
            headers=people["sales"],
            json={"customer_id": customer["id"], "raw_text": ENQUIRY,
                  "items": [{"material_grade": "EN8", "shape": "round", "diameter_mm": 28,
                             "length_mm": 3000, "quantity": 5, "quantity_unit": "mt"}]},
        ).json()
        client.post(
            f"/api/v1/rfqs/{rfq['id']}/costing",
            headers=people["costing"],
            json={"target_gross_margin_percent": 18},
        )
        quotation = client.post(
            "/api/v1/quotations", headers=people["costing"], json={"rfq_id": rfq["id"]}
        ).json()

        response = client.post(
            f"/api/v1/quotations/{quotation['id']}/convert-to-order",
            headers=people["sales"],
            json={},
        )
        assert response.status_code == 422
        assert "approved" in response.json()["error"]["message"]

    def test_a_quotation_converts_to_an_order_only_once(self, client, master_data, people):
        customer = client.post(
            "/api/v1/customers", headers=people["sales"], json={"company_name": "DEMO Co 3"}
        ).json()
        rfq = client.post(
            "/api/v1/rfqs",
            headers=people["sales"],
            json={"customer_id": customer["id"], "raw_text": ENQUIRY,
                  "items": [{"material_grade": "EN8", "shape": "round", "diameter_mm": 28,
                             "length_mm": 3000, "quantity": 1, "quantity_unit": "mt"}]},
        ).json()
        client.post(
            f"/api/v1/rfqs/{rfq['id']}/costing",
            headers=people["costing"],
            json={"target_gross_margin_percent": 25},
        )
        quotation = client.post(
            "/api/v1/quotations", headers=people["costing"], json={"rfq_id": rfq["id"]}
        ).json()
        client.post(
            f"/api/v1/quotations/{quotation['id']}/approve",
            headers=people["management"], json={},
        )
        first = client.post(
            f"/api/v1/quotations/{quotation['id']}/convert-to-order",
            headers=people["sales"], json={},
        )
        assert first.status_code == 201

        second = client.post(
            f"/api/v1/quotations/{quotation['id']}/convert-to-order",
            headers=people["sales"], json={},
        )
        assert second.status_code == 422
        assert "already been converted" in second.json()["error"]["message"]

    def test_healthy_margin_needs_no_approval(self, client, master_data, people):
        """A small, well-priced job should pass straight through."""
        customer = client.post(
            "/api/v1/customers", headers=people["sales"], json={"company_name": "DEMO Co 4"}
        ).json()
        rfq = client.post(
            "/api/v1/rfqs",
            headers=people["sales"],
            json={"customer_id": customer["id"], "raw_text": ENQUIRY,
                  "items": [{"material_grade": "EN8", "shape": "round", "diameter_mm": 28,
                             "length_mm": 3000, "quantity": 500, "quantity_unit": "kg"}]},
        ).json()
        client.post(
            f"/api/v1/rfqs/{rfq['id']}/costing",
            headers=people["costing"],
            json={"target_gross_margin_percent": 22, "process_yield_percent": 95},
        )
        quotation = client.post(
            "/api/v1/quotations", headers=people["costing"], json={"rfq_id": rfq["id"]}
        ).json()
        assert quotation["status"] == "draft"
        assert quotation["approval_required"] is False

    def test_sending_requires_approval_first(self, client, master_data, people):
        """Nothing reaches a customer before management has signed it off."""
        customer = client.post(
            "/api/v1/customers", headers=people["sales"], json={"company_name": "DEMO Co 5"}
        ).json()
        rfq = client.post(
            "/api/v1/rfqs",
            headers=people["sales"],
            json={"customer_id": customer["id"], "raw_text": ENQUIRY,
                  "items": [{"material_grade": "EN8", "shape": "round", "diameter_mm": 28,
                             "length_mm": 3000, "quantity": 5, "quantity_unit": "mt"}]},
        ).json()
        client.post(
            f"/api/v1/rfqs/{rfq['id']}/costing",
            headers=people["costing"],
            json={"target_gross_margin_percent": 8},
        )
        quotation = client.post(
            "/api/v1/quotations", headers=people["costing"], json={"rfq_id": rfq["id"]}
        ).json()
        response = client.post(
            f"/api/v1/quotations/{quotation['id']}/mark-sent", headers=people["sales"]
        )
        assert response.status_code == 422
        assert "must be approved" in response.json()["error"]["message"]
