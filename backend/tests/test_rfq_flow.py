"""Tests for the RFQ workflow: intake, extraction, review (Modules C, D, E)."""

import io

import pytest

from app.models import AuditLog, RFQStatus, ValidationStatus

DEMO_ENQUIRY = (
    "Please quote EN8 round bar 28mm dia x 3 mtr, h9 tolerance, 5 MT, "
    "bright finish, EN 10204 3.1 certificate, delivery in 15 days to Faridabad."
)


@pytest.fixture
def customer(client, sales_user, auth_headers):
    response = client.post(
        "/api/v1/customers",
        headers=auth_headers(sales_user),
        json={"company_name": "DEMO Engineering Works", "contact_person": "Demo Contact"},
    )
    assert response.status_code == 201
    return response.json()


class TestCustomers:
    def test_create_and_fetch(self, client, customer, sales_user, auth_headers):
        response = client.get(
            f"/api/v1/customers/{customer['id']}", headers=auth_headers(sales_user)
        )
        assert response.status_code == 200
        assert response.json()["company_name"] == "DEMO Engineering Works"

    def test_duplicate_company_name_is_refused(self, client, customer, sales_user, auth_headers):
        response = client.post(
            "/api/v1/customers",
            headers=auth_headers(sales_user),
            json={"company_name": "demo engineering works"},
        )
        assert response.status_code == 422
        assert "already exists" in response.json()["error"]["message"]

    def test_search_matches_partial_names(self, client, customer, sales_user, auth_headers):
        response = client.get(
            "/api/v1/customers", headers=auth_headers(sales_user), params={"search": "engineering"}
        )
        assert len(response.json()) == 1

    def test_viewer_cannot_create_but_can_read(self, client, viewer_user, auth_headers):
        headers = auth_headers(viewer_user)
        assert client.post(
            "/api/v1/customers", headers=headers, json={"company_name": "X"}
        ).status_code == 403
        assert client.get("/api/v1/customers", headers=headers).status_code == 200

    def test_deactivate_keeps_the_record(self, client, customer, sales_user, auth_headers):
        """Deleting would orphan every quotation and order that refers to them."""
        headers = auth_headers(sales_user)
        client.delete(f"/api/v1/customers/{customer['id']}", headers=headers)
        response = client.get(f"/api/v1/customers/{customer['id']}", headers=headers)
        assert response.status_code == 200
        assert response.json()["is_active"] is False

    def test_history_totals(self, client, customer, sales_user, auth_headers):
        headers = auth_headers(sales_user)
        client.post(
            "/api/v1/rfqs",
            headers=headers,
            json={"customer_id": customer["id"], "source_type": "email", "raw_text": DEMO_ENQUIRY},
        )
        body = client.get(
            f"/api/v1/customers/{customer['id']}/history", headers=headers
        ).json()
        assert body["total_rfqs"] == 1
        assert body["total_orders"] == 0
        assert len(body["recent_rfqs"]) == 1


class TestRFQIntake:
    def test_create_from_text(self, client, customer, sales_user, auth_headers):
        response = client.post(
            "/api/v1/rfqs",
            headers=auth_headers(sales_user),
            json={"customer_id": customer["id"], "source_type": "email", "raw_text": DEMO_ENQUIRY},
        )
        assert response.status_code == 201
        body = response.json()
        assert body["rfq_number"].startswith("RFQ-")
        assert body["status"] == "draft"
        assert body["customer_name"] == "DEMO Engineering Works"

    def test_rfq_numbers_increment(self, client, sales_user, auth_headers):
        headers = auth_headers(sales_user)
        numbers = [
            client.post(
                "/api/v1/rfqs", headers=headers, json={"raw_text": DEMO_ENQUIRY}
            ).json()["rfq_number"]
            for _ in range(3)
        ]
        assert len(set(numbers)) == 3
        assert numbers[0].endswith("0001") and numbers[2].endswith("0003")

    def test_unknown_customer_is_refused(self, client, sales_user, auth_headers):
        response = client.post(
            "/api/v1/rfqs",
            headers=auth_headers(sales_user),
            json={"customer_id": 9999, "raw_text": "test"},
        )
        assert response.status_code == 404

    def test_viewer_cannot_create_an_enquiry(self, client, viewer_user, auth_headers):
        response = client.post(
            "/api/v1/rfqs", headers=auth_headers(viewer_user), json={"raw_text": DEMO_ENQUIRY}
        )
        assert response.status_code == 403


class TestUploads:
    def test_text_file_upload_extracts_content(self, client, sales_user, auth_headers):
        response = client.post(
            "/api/v1/rfqs/upload",
            headers=auth_headers(sales_user),
            files={"file": ("enquiry.txt", io.BytesIO(DEMO_ENQUIRY.encode()), "text/plain")},
        )
        assert response.status_code == 201
        assert response.json()["extracted_characters"] > 50

    def test_csv_upload_is_flattened_to_readable_text(self, client, sales_user, auth_headers):
        csv = b"Grade,Shape,Size,Length,Qty\nEN8,Round,28mm,3mtr,5MT\n"
        response = client.post(
            "/api/v1/rfqs/upload",
            headers=auth_headers(sales_user),
            files={"file": ("enquiry.csv", io.BytesIO(csv), "text/csv")},
        )
        assert response.status_code == 201
        assert "EN8" in response.json()["rfq"]["raw_text"]

    def test_image_upload_explains_why_there_is_no_text(self, client, sales_user, auth_headers):
        png = b"\x89PNG\r\n\x1a\n" + b"\x00" * 64
        response = client.post(
            "/api/v1/rfqs/upload",
            headers=auth_headers(sales_user),
            files={"file": ("whatsapp.png", io.BytesIO(png), "image/png")},
        )
        assert response.status_code == 201
        assert "vision-capable" in response.json()["extraction_note"]

    def test_executable_upload_is_rejected(self, client, sales_user, auth_headers):
        response = client.post(
            "/api/v1/rfqs/upload",
            headers=auth_headers(sales_user),
            files={"file": ("virus.exe", io.BytesIO(b"MZ\x90\x00"), "application/octet-stream")},
        )
        assert response.status_code == 422
        assert "cannot be uploaded" in response.json()["error"]["message"]

    def test_file_renamed_to_pdf_is_detected_by_its_content(self, client, sales_user, auth_headers):
        """An extension is a claim; the leading bytes are evidence."""
        response = client.post(
            "/api/v1/rfqs/upload",
            headers=auth_headers(sales_user),
            files={"file": ("fake.pdf", io.BytesIO(b"MZ\x90 not a pdf"), "application/pdf")},
        )
        assert response.status_code == 422
        assert "does not look like a real" in response.json()["error"]["message"]

    def test_empty_file_is_rejected(self, client, sales_user, auth_headers):
        response = client.post(
            "/api/v1/rfqs/upload",
            headers=auth_headers(sales_user),
            files={"file": ("empty.txt", io.BytesIO(b""), "text/plain")},
        )
        assert response.status_code == 422


class TestExtraction:
    @pytest.fixture
    def rfq(self, client, customer, sales_user, auth_headers):
        return client.post(
            "/api/v1/rfqs",
            headers=auth_headers(sales_user),
            json={"customer_id": customer["id"], "source_type": "email", "raw_text": DEMO_ENQUIRY},
        ).json()

    def test_extraction_reads_the_specification(self, client, rfq, sales_user, auth_headers):
        response = client.post(
            f"/api/v1/rfqs/{rfq['id']}/extract", headers=auth_headers(sales_user)
        )
        assert response.status_code == 200
        body = response.json()

        values = {f["field_name"]: f["extracted_value"] for f in body["latest_extraction"]["fields"]}
        assert values["material_grade"] == "EN8"
        assert values["shape"] == "round"
        assert float(values["diameter_mm"]) == 28.0
        assert float(values["length_mm"]) == 3000.0
        assert values["tolerance"] == "h9"

    def test_extraction_never_auto_approves(self, client, rfq, sales_user, auth_headers):
        """Rule 2: the enquiry waits for a person, it does not proceed on its own."""
        body = client.post(
            f"/api/v1/rfqs/{rfq['id']}/extract", headers=auth_headers(sales_user)
        ).json()
        assert body["status"] == "needs_review"
        assert all(
            f["validation_status"] == "unreviewed" for f in body["latest_extraction"]["fields"]
        )

    def test_every_value_carries_its_evidence(self, client, rfq, sales_user, auth_headers):
        body = client.post(
            f"/api/v1/rfqs/{rfq['id']}/extract", headers=auth_headers(sales_user)
        ).json()
        found = [f for f in body["latest_extraction"]["fields"] if f["extracted_value"]]
        assert found
        for field in found:
            assert field["source_snippet"], f"{field['field_name']} has no source snippet"
            assert field["confidence"] > 0

    def test_missing_fields_are_reported_not_invented(self, client, customer, sales_user, auth_headers):
        vague = client.post(
            "/api/v1/rfqs",
            headers=auth_headers(sales_user),
            json={"raw_text": "please quote some steel bars urgently"},
        ).json()
        body = client.post(
            f"/api/v1/rfqs/{vague['id']}/extract", headers=auth_headers(sales_user)
        ).json()

        extraction = body["latest_extraction"]
        assert "material_grade" in extraction["missing_fields"]
        assert extraction["overall_confidence"] == 0.0
        values = {f["field_name"]: f["extracted_value"] for f in extraction["fields"]}
        assert values.get("material_grade") is None
        assert values.get("diameter_mm") is None

    def test_ambiguities_are_surfaced(self, client, sales_user, auth_headers):
        multi = client.post(
            "/api/v1/rfqs",
            headers=auth_headers(sales_user),
            json={"raw_text": "Quote EN8 round 28mm 3mtr 2MT and also EN19 round 40mm 6mtr 3MT"},
        ).json()
        body = client.post(
            f"/api/v1/rfqs/{multi['id']}/extract", headers=auth_headers(sales_user)
        ).json()
        assert any("Several grades" in a for a in body["latest_extraction"]["ambiguities"])

    def test_extraction_without_text_gives_a_helpful_error(self, client, sales_user, auth_headers):
        empty = client.post(
            "/api/v1/rfqs", headers=auth_headers(sales_user), json={"raw_text": None}
        ).json()
        response = client.post(
            f"/api/v1/rfqs/{empty['id']}/extract", headers=auth_headers(sales_user)
        )
        assert response.status_code == 422
        assert "no text to read" in response.json()["error"]["message"]

    def test_extraction_is_audited(self, client, db, rfq, sales_user, auth_headers):
        client.post(f"/api/v1/rfqs/{rfq['id']}/extract", headers=auth_headers(sales_user))
        entries = db.query(AuditLog).filter(AuditLog.action == "ai_extraction").all()
        assert len(entries) == 1
        assert "confidence" in entries[0].summary


class TestHumanReview:
    @pytest.fixture
    def extracted(self, client, customer, sales_user, auth_headers):
        rfq = client.post(
            "/api/v1/rfqs",
            headers=auth_headers(sales_user),
            json={"customer_id": customer["id"], "raw_text": DEMO_ENQUIRY},
        ).json()
        return client.post(
            f"/api/v1/rfqs/{rfq['id']}/extract", headers=auth_headers(sales_user)
        ).json()

    def test_confirmed_fields_are_written_to_the_specification(
        self, client, extracted, sales_user, auth_headers
    ):
        fields = extracted["latest_extraction"]["fields"]
        reviews = [
            {"field_id": f["id"], "validation_status": "confirmed"}
            for f in fields
            if f["extracted_value"]
        ]
        response = client.patch(
            f"/api/v1/rfqs/{extracted['id']}/review",
            headers=auth_headers(sales_user),
            json={"field_reviews": reviews, "apply_to_items": True},
        )
        assert response.status_code == 200
        item = response.json()["items"][0]
        assert item["material_grade"] == "EN8"
        assert item["diameter_mm"] == 28.0
        assert item["quantity_kg"] == 5000.0  # 5 MT converted by tested code

    def test_unreviewed_fields_never_reach_the_specification(
        self, client, extracted, sales_user, auth_headers
    ):
        """Nothing is applied until a person says so."""
        response = client.patch(
            f"/api/v1/rfqs/{extracted['id']}/review",
            headers=auth_headers(sales_user),
            json={"field_reviews": [], "apply_to_items": True},
        )
        item = response.json()["items"][0]
        assert item["material_grade"] is None
        assert item["diameter_mm"] is None

    def test_a_correction_overrides_the_ai_and_is_audited(
        self, client, db, extracted, sales_user, auth_headers
    ):
        grade_field = next(
            f for f in extracted["latest_extraction"]["fields"] if f["field_name"] == "material_grade"
        )
        response = client.patch(
            f"/api/v1/rfqs/{extracted['id']}/review",
            headers=auth_headers(sales_user),
            json={
                "field_reviews": [
                    {
                        "field_id": grade_field["id"],
                        "validation_status": "corrected",
                        "corrected_value": "EN19",
                    }
                ],
                "apply_to_items": True,
            },
        )
        assert response.json()["items"][0]["material_grade"] == "EN19"

        entry = db.query(AuditLog).filter(AuditLog.action == "manual_correction").one()
        assert entry.old_value == "EN8"
        assert entry.new_value == "EN19"

    def test_review_can_advance_the_status(self, client, extracted, sales_user, auth_headers):
        response = client.patch(
            f"/api/v1/rfqs/{extracted['id']}/review",
            headers=auth_headers(sales_user),
            json={"field_reviews": [], "mark_ready_for_costing": True},
        )
        assert response.json()["status"] == "ready_for_costing"

    def test_reviewing_a_field_from_another_enquiry_is_refused(
        self, client, extracted, sales_user, auth_headers
    ):
        other = client.post(
            "/api/v1/rfqs", headers=auth_headers(sales_user), json={"raw_text": DEMO_ENQUIRY}
        ).json()
        other_extract = client.post(
            f"/api/v1/rfqs/{other['id']}/extract", headers=auth_headers(sales_user)
        ).json()
        foreign_field = other_extract["latest_extraction"]["fields"][0]["id"]

        response = client.patch(
            f"/api/v1/rfqs/{extracted['id']}/review",
            headers=auth_headers(sales_user),
            json={
                "field_reviews": [
                    {"field_id": foreign_field, "validation_status": "confirmed"}
                ]
            },
        )
        assert response.status_code == 422
        assert "does not belong to" in response.json()["error"]["message"]


class TestStatusMachine:
    def test_illegal_status_jump_is_blocked(self, client, sales_user, auth_headers):
        rfq = client.post(
            "/api/v1/rfqs", headers=auth_headers(sales_user), json={"raw_text": DEMO_ENQUIRY}
        ).json()
        response = client.patch(
            f"/api/v1/rfqs/{rfq['id']}",
            headers=auth_headers(sales_user),
            json={"status": "won"},
        )
        assert response.status_code == 422
        assert "cannot move to" in response.json()["error"]["message"]

    def test_allowed_next_statuses_are_published_for_the_ui(
        self, client, sales_user, auth_headers
    ):
        rfq = client.post(
            "/api/v1/rfqs", headers=auth_headers(sales_user), json={"raw_text": DEMO_ENQUIRY}
        ).json()
        assert set(rfq["allowed_next_statuses"]) == {"processing", "needs_review", "cancelled"}

    def test_status_change_is_audited(self, client, sales_user, auth_headers):
        rfq = client.post(
            "/api/v1/rfqs", headers=auth_headers(sales_user), json={"raw_text": DEMO_ENQUIRY}
        ).json()
        client.patch(
            f"/api/v1/rfqs/{rfq['id']}",
            headers=auth_headers(sales_user),
            json={"status": "processing"},
        )
        history = client.get(
            f"/api/v1/rfqs/{rfq['id']}/audit", headers=auth_headers(sales_user)
        ).json()
        assert any(e["action"] == "status_change" for e in history)
