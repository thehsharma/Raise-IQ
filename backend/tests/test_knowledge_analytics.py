"""Tests for the knowledge base, dashboard and search (Modules N, O, P)."""

import pytest

from app.domain.retrieval import RetrievalIndex, chunk_document


@pytest.fixture
def documents(db):
    """Load the demo reference documents."""
    from app.db.seed import _seed_documents

    _seed_documents(db)
    db.commit()


class TestRetrieval:
    @pytest.fixture
    def index(self):
        from app.db.seed import DEMO_DOCUMENTS

        passages = []
        for i, doc in enumerate(DEMO_DOCUMENTS, start=1):
            passages += chunk_document(i, doc["title"], doc["doc_type"], doc["content"])
        return RetrievalIndex(passages)

    @pytest.mark.parametrize(
        "question,expected_document",
        [
            ("what tolerance can we achieve on drawn bar?", "Tolerance"),
            ("is EN19 comparable to 4140?", "Equivalence"),
            ("how should bar be packed for export?", "Packaging"),
            ("what are the standard payment terms?", "Quotation Terms"),
        ],
    )
    def test_relevant_questions_find_the_right_document(
        self, index, question, expected_document
    ):
        hits = index.search(question)
        assert index.is_relevant(question, hits)
        assert expected_document in hits[0].passage.document_title

    @pytest.mark.parametrize(
        "question",
        [
            "what is the share price of the company",
            "who is the chief executive officer",
            "how many employees work here",
            "what was last year's turnover",
        ],
    )
    def test_questions_the_documents_do_not_cover_are_refused(self, index, question):
        """The test that matters. An invented internal policy is worse than
        no answer, because staff act on it.

        'share price of the company' is the specific case that motivated
        weighting coverage by IDF: it matched 'price' and 'company' and would
        otherwise have answered with a paragraph about wooden boxes.
        """
        hits = index.search(question)
        assert not index.is_relevant(question, hits)

    def test_rare_words_count_for_more_than_common_ones(self, index):
        """'h9' is distinctive; 'bar' appears everywhere."""
        assert index.idf("h9") > index.idf("bar")

    def test_every_hit_reports_why_it_matched(self, index):
        hits = index.search("tolerance grades for drawn bar")
        assert hits[0].matched_terms
        assert hits[0].citation


class TestKnowledgeEndpoint:
    def test_an_answerable_question_returns_citations(
        self, client, documents, sales_user, auth_headers
    ):
        body = client.post(
            "/api/v1/knowledge/ask",
            headers=auth_headers(sales_user),
            json={"question": "what tolerance can we hold on drawn bright bar?"},
        ).json()
        assert body["answered"] is True
        assert body["citations"]
        assert body["citations"][0]["document_title"]
        assert body["citations"][0]["excerpt"]

    def test_an_unanswerable_question_says_so_rather_than_guessing(
        self, client, documents, sales_user, auth_headers
    ):
        body = client.post(
            "/api/v1/knowledge/ask",
            headers=auth_headers(sales_user),
            json={"question": "what is the company's annual turnover?"},
        ).json()
        assert body["answered"] is False
        assert "do not cover this question" in body["answer"]

    def test_with_no_documents_it_says_there_is_nothing_to_search(
        self, client, sales_user, auth_headers
    ):
        body = client.post(
            "/api/v1/knowledge/ask",
            headers=auth_headers(sales_user),
            json={"question": "anything at all"},
        ).json()
        assert body["answered"] is False
        assert "No company documents" in body["answer"]

    def test_offline_answers_are_extractive(self, client, documents, sales_user, auth_headers):
        """In mock mode the answer quotes the source, so it cannot invent."""
        body = client.post(
            "/api/v1/knowledge/ask",
            headers=auth_headers(sales_user),
            json={"question": "what tolerance grades are achievable?"},
        ).json()
        assert body["mode"] == "mock"
        assert any("quotes the matching passages" in n for n in body["notes"])

    def test_only_management_can_add_documents(
        self, client, sales_user, management_user, auth_headers
    ):
        payload = {"title": "Test doc", "doc_type": "test", "content": "Some content here."}
        assert client.post(
            "/api/v1/knowledge/documents", headers=auth_headers(sales_user), json=payload
        ).status_code == 403
        assert client.post(
            "/api/v1/knowledge/documents", headers=auth_headers(management_user), json=payload
        ).status_code == 201

    def test_an_added_document_is_searchable_immediately(
        self, client, management_user, auth_headers
    ):
        headers = auth_headers(management_user)
        client.post(
            "/api/v1/knowledge/documents",
            headers=headers,
            json={
                "title": "Chamfering Procedure",
                "doc_type": "procedure",
                "content": "All bar ends must be chamfered at 30 degrees before dispatch "
                           "to prevent handling injuries and thread damage.",
            },
        )
        body = client.post(
            "/api/v1/knowledge/ask",
            headers=headers,
            json={"question": "how should bar ends be chamfered?"},
        ).json()
        assert body["answered"] is True
        assert "Chamfering" in body["citations"][0]["document_title"]


class TestDashboard:
    def test_empty_system_reports_zeroes_not_errors(self, client, sales_user, auth_headers):
        body = client.get("/api/v1/dashboard", headers=auth_headers(sales_user)).json()
        assert body["total_rfqs"] == 0
        assert body["conversion_rate_percent"] == 0.0

    def test_counts_reflect_real_records(self, client, master_data, sales_user, auth_headers):
        headers = auth_headers(sales_user)
        for _ in range(3):
            client.post("/api/v1/rfqs", headers=headers, json={"raw_text": "EN8 round 28mm"})
        body = client.get("/api/v1/dashboard", headers=headers).json()
        assert body["total_rfqs"] == 3

    def test_demo_data_is_declared_prominently(
        self, client, master_data, sales_user, auth_headers
    ):
        """A dashboard is the most screenshot-able screen in any product."""
        body = client.get("/api/v1/dashboard", headers=auth_headers(sales_user)).json()
        assert body["contains_demo_data"] is True
        assert "DEMO" in body["data_note"]

    def test_status_breakdown_is_returned(self, client, master_data, sales_user, auth_headers):
        headers = auth_headers(sales_user)
        client.post("/api/v1/rfqs", headers=headers, json={"raw_text": "EN8 round 28mm"})
        body = client.get("/api/v1/dashboard", headers=headers).json()
        assert any(row["status"] == "draft" for row in body["rfq_status_breakdown"])


class TestGlobalSearch:
    @pytest.fixture
    def data(self, client, master_data, sales_user, auth_headers):
        headers = auth_headers(sales_user)
        customer = client.post(
            "/api/v1/customers", headers=headers, json={"company_name": "DEMO Bearing Works"}
        ).json()
        rfq = client.post(
            "/api/v1/rfqs",
            headers=headers,
            json={
                "customer_id": customer["id"],
                "raw_text": "EN31 round bar 50mm for bearings",
                "items": [{"material_grade": "EN31", "shape": "round", "diameter_mm": 50}],
            },
        ).json()
        return {"customer": customer, "rfq": rfq, "headers": headers}

    def test_search_by_rfq_number(self, client, data):
        body = client.get(
            "/api/v1/search", headers=data["headers"], params={"q": data["rfq"]["rfq_number"]}
        ).json()
        assert any(r["entity_type"] == "rfq" for r in body["results"])

    def test_search_by_customer_name_finds_both_customer_and_enquiry(self, client, data):
        body = client.get(
            "/api/v1/search", headers=data["headers"], params={"q": "Bearing"}
        ).json()
        types = {r["entity_type"] for r in body["results"]}
        assert "customer" in types
        assert "rfq" in types

    def test_search_by_material_grade(self, client, data):
        body = client.get(
            "/api/v1/search", headers=data["headers"], params={"q": "EN31"}
        ).json()
        assert body["total"] >= 1

    def test_search_needs_at_least_two_characters(self, client, data):
        response = client.get("/api/v1/search", headers=data["headers"], params={"q": "a"})
        assert response.status_code == 422


class TestLifecycle:
    def test_stages_are_reported_in_order_with_completion(
        self, client, master_data, sales_user, auth_headers
    ):
        headers = auth_headers(sales_user)
        rfq = client.post(
            "/api/v1/rfqs", headers=headers, json={"raw_text": "EN8 round 28mm x 3mtr 5MT h9"}
        ).json()
        client.post(f"/api/v1/rfqs/{rfq['id']}/extract", headers=headers)

        body = client.get(f"/api/v1/rfqs/{rfq['id']}/lifecycle", headers=headers).json()
        stages = [s["stage"] for s in body["stages"]]
        assert stages == [
            "Enquiry received", "AI extraction", "Human review", "Costing",
            "Quotation", "Approval", "Order", "Production job card",
        ]
        assert body["stages"][0]["complete"] is True   # received
        assert body["stages"][1]["complete"] is True   # extracted
        assert body["stages"][2]["complete"] is False  # not reviewed yet
        assert body["stages"][-1]["complete"] is False # no job card yet
