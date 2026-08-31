"""Tests for approval policy, quotation assembly and PDF output (Modules I, J, L)."""

from decimal import Decimal as D

import pytest

from app.domain.approval_policy import ApprovalPolicy, evaluate

POLICY = ApprovalPolicy(
    min_margin_percent=D("12"),
    max_discount_percent=D("5"),
    order_value_threshold=D("500000"),
    is_demo=True,
)


class TestApprovalPolicy:
    def test_healthy_quotation_needs_no_approval(self):
        decision = evaluate(
            POLICY, gross_margin_percent=D("18"), discount_percent=D("0"),
            order_value=D("100000"),
        )
        assert decision.approval_required is False

    def test_thin_margin_triggers_approval(self):
        decision = evaluate(
            POLICY, gross_margin_percent=D("8"), discount_percent=D("0"),
            order_value=D("100000"),
        )
        assert decision.approval_required is True
        assert "min_margin" in decision.triggered_rules

    def test_large_discount_triggers_approval(self):
        decision = evaluate(
            POLICY, gross_margin_percent=D("20"), discount_percent=D("9"),
            order_value=D("100000"),
        )
        assert "max_discount" in decision.triggered_rules

    def test_large_order_triggers_approval(self):
        decision = evaluate(
            POLICY, gross_margin_percent=D("20"), discount_percent=D("0"),
            order_value=D("900000"),
        )
        assert "order_value" in decision.triggered_rules

    def test_every_broken_rule_is_reported_not_just_the_first(self):
        """Management should see the whole picture, not one symptom of it."""
        decision = evaluate(
            POLICY, gross_margin_percent=D("2"), discount_percent=D("20"),
            order_value=D("900000"),
        )
        assert len(decision.triggered_rules) == 3
        assert len(decision.reasons) == 3

    def test_below_cost_pricing_gets_its_own_warning(self):
        decision = evaluate(
            POLICY, gross_margin_percent=D("-5"), discount_percent=D("0"),
            order_value=D("100000"),
        )
        assert any("BELOW cost" in w for w in decision.warnings)

    def test_demo_thresholds_are_declared(self):
        decision = evaluate(
            POLICY, gross_margin_percent=D("20"), discount_percent=D("0"),
            order_value=D("1000"),
        )
        assert any("PLACEHOLDER" in w for w in decision.warnings)

    def test_thresholds_are_configurable_not_hard_coded(self):
        strict = ApprovalPolicy(D("30"), D("1"), D("10000"), is_demo=False)
        decision = evaluate(
            strict, gross_margin_percent=D("18"), discount_percent=D("0"),
            order_value=D("50000"),
        )
        assert decision.approval_required is True


@pytest.fixture
def quoted(client, master_data, sales_user, costing_user, auth_headers):
    """An enquiry taken all the way to a quotation."""
    sales, costing = auth_headers(sales_user), auth_headers(costing_user)
    customer = client.post(
        "/api/v1/customers",
        headers=sales,
        json={
            "company_name": "DEMO Precision Works",
            "billing_address": "Unit 00, Sector 00 (DEMO)",
            "gst_number": "00BBBBB0000B0Z0",
        },
    ).json()
    rfq = client.post(
        "/api/v1/rfqs",
        headers=sales,
        json={
            "customer_id": customer["id"],
            "raw_text": "EN8 round 28mm x 3mtr h9, 5 MT",
            "items": [
                {
                    "material_grade": "EN8", "shape": "round", "diameter_mm": 28,
                    "length_mm": 3000, "tolerance": "h9", "quantity": 5,
                    "quantity_unit": "mt", "surface_finish": "bright",
                }
            ],
        },
    ).json()
    client.post(
        f"/api/v1/rfqs/{rfq['id']}/costing",
        headers=costing,
        json={"process_yield_percent": 92, "target_gross_margin_percent": 18, "tax_percent": 18},
    )
    quotation = client.post(
        "/api/v1/quotations",
        headers=costing,
        json={
            "rfq_id": rfq["id"],
            "delivery_terms": "30 days",
            "payment_terms": "30 days from invoice",
            "freight_terms": "Ex-works",
            "notes": "Test certificate included.",
        },
    ).json()
    return {"rfq": rfq, "quotation": quotation, "customer": customer}


class TestQuotationAssembly:
    def test_lines_are_built_from_stored_costings(self, quoted):
        item = quoted["quotation"]["items"][0]
        assert item["material_grade"] == "EN8"
        assert item["size_description"] == "Ø28 mm"
        assert item["quantity_kg"] == 5000.0
        assert item["rate_per_kg"] > 0

    def test_totals_reconcile(self, quoted):
        q = quoted["quotation"]
        assert q["total_value"] == pytest.approx(q["subtotal"] + q["tax_amount"], abs=0.01)

    def test_quotation_number_and_validity_are_set(self, quoted):
        q = quoted["quotation"]
        assert q["quotation_number"].startswith("QT-")
        assert q["valid_until"] > q["quotation_date"]

    def test_size_description_follows_the_shape(
        self, client, master_data, sales_user, costing_user, auth_headers
    ):
        """A hex bar is described across flats, a flat bar as width x thickness."""
        from app.services.quotation_service import describe_size

        class Item:
            shape = "hex"
            across_flats_mm = 25.0
            diameter_mm = width_mm = thickness_mm = None

        assert describe_size(Item()) == "AF 25 mm"

        class Flat:
            shape = "flat"
            width_mm, thickness_mm = 50.0, 12.0
            diameter_mm = across_flats_mm = None

        assert describe_size(Flat()) == "50 x 12 mm"


class TestApprovalWorkflow:
    def test_only_management_can_approve(self, client, quoted, sales_user, costing_user, auth_headers):
        quotation_id = quoted["quotation"]["id"]
        for user in (sales_user, costing_user):
            response = client.post(
                f"/api/v1/quotations/{quotation_id}/approve",
                headers=auth_headers(user),
                json={},
            )
            assert response.status_code == 403

    def test_approval_records_who_and_when(self, client, quoted, management_user, auth_headers):
        body = client.post(
            f"/api/v1/quotations/{quoted['quotation']['id']}/approve",
            headers=auth_headers(management_user),
            json={"notes": "Approved."},
        ).json()
        assert body["status"] == "approved"
        assert body["approved_by_name"] == "Demo Management"
        assert body["approved_at"]

    def test_approving_twice_is_refused(self, client, quoted, management_user, auth_headers):
        headers = auth_headers(management_user)
        quotation_id = quoted["quotation"]["id"]
        client.post(f"/api/v1/quotations/{quotation_id}/approve", headers=headers, json={})
        second = client.post(
            f"/api/v1/quotations/{quotation_id}/approve", headers=headers, json={}
        )
        assert second.status_code == 422
        assert "already approved" in second.json()["error"]["message"]

    def test_rejected_quotation_cannot_be_approved(
        self, client, quoted, management_user, auth_headers
    ):
        headers = auth_headers(management_user)
        quotation_id = quoted["quotation"]["id"]
        client.post(f"/api/v1/quotations/{quotation_id}/reject", headers=headers,
                    json={"notes": "Margin too low."})
        response = client.post(
            f"/api/v1/quotations/{quotation_id}/approve", headers=headers, json={}
        )
        assert response.status_code == 422
        assert "revised quotation" in response.json()["error"]["message"]

    def test_price_change_at_approval_is_audited(
        self, client, db, quoted, management_user, auth_headers
    ):
        from app.models import AuditLog

        client.post(
            f"/api/v1/quotations/{quoted['quotation']['id']}/approve",
            headers=auth_headers(management_user),
            json={"approved_price": 450000.0, "notes": "Negotiated."},
        )
        entry = db.query(AuditLog).filter(AuditLog.action == "margin_changed").one()
        assert entry.new_value == "450000.0"


class TestQuotationPDF:
    def test_pdf_renders_and_contains_the_commercial_facts(
        self, client, quoted, management_user, sales_user, auth_headers
    ):
        import io

        from pypdf import PdfReader

        quotation_id = quoted["quotation"]["id"]
        client.post(
            f"/api/v1/quotations/{quotation_id}/approve",
            headers=auth_headers(management_user), json={},
        )
        response = client.get(
            f"/api/v1/quotations/{quotation_id}/pdf", headers=auth_headers(sales_user)
        )
        assert response.status_code == 200
        assert response.content.startswith(b"%PDF")

        text = "\n".join(page.extract_text() for page in PdfReader(io.BytesIO(response.content)).pages)

        # Everything Module J requires must actually be on the page.
        assert quoted["quotation"]["quotation_number"] in text
        assert "DEMO Precision Works" in text
        assert "EN8" in text
        assert "h9" in text
        assert "QUOTATION" in text
        assert "Ex-works" in text
        assert "Authorised Signatory" in text

    def test_pdf_built_from_demo_rates_says_so_on_its_face(
        self, client, quoted, sales_user, auth_headers
    ):
        """A convincing PDF is the artefact most likely to be mistaken for real."""
        import io

        from pypdf import PdfReader

        response = client.get(
            f"/api/v1/quotations/{quoted['quotation']['id']}/pdf",
            headers=auth_headers(sales_user),
        )
        text = PdfReader(io.BytesIO(response.content)).pages[0].extract_text()
        assert "DEMONSTRATION DOCUMENT" in text
        assert "NOT A VALID COMMERCIAL OFFER" in text

    def test_pdf_requires_authentication(self, client, quoted):
        response = client.get(f"/api/v1/quotations/{quoted['quotation']['id']}/pdf")
        assert response.status_code == 401
