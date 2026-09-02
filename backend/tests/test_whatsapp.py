"""Tests for the WhatsApp channel (Module U)."""

import hashlib
import hmac
import json

import pytest

from app.models import MessageDirection, MessageStatus, RFQ, WhatsAppContact, WhatsAppMessage
from app.services.whatsapp.base import (
    parse_statuses,
    parse_webhook,
    verify_signature,
    verify_subscription,
)
from tests.conftest import whatsapp_payload

WEBHOOK = "/api/v1/whatsapp/webhook"


class TestSignatureVerification:
    """The most security-critical code in the module.

    The webhook URL is public. Without these checks anyone who finds it could
    inject fabricated customer enquiries with a phone number of their choosing.
    """

    def _sign(self, body: bytes, secret: str) -> str:
        return "sha256=" + hmac.new(secret.encode(), body, hashlib.sha256).hexdigest()

    def test_a_correctly_signed_body_is_accepted(self):
        body = b'{"hello":"world"}'
        assert verify_signature(body, self._sign(body, "secret"), "secret") is True

    def test_a_tampered_body_is_rejected(self):
        body = b'{"hello":"world"}'
        signature = self._sign(body, "secret")
        assert verify_signature(body + b" ", signature, "secret") is False

    def test_a_signature_from_the_wrong_secret_is_rejected(self):
        body = b'{"hello":"world"}'
        assert verify_signature(body, self._sign(body, "attacker"), "secret") is False

    @pytest.mark.parametrize("header", [None, "", "abc", "sha1=deadbeef"])
    def test_missing_or_malformed_headers_are_rejected(self, header):
        assert verify_signature(b"{}", header, "secret") is False

    def test_verification_fails_closed_with_no_secret_configured(self):
        """A missing secret must never mean 'allow everything'."""
        assert verify_signature(b"{}", "sha256=whatever", "") is False


class TestSubscriptionHandshake:
    def test_correct_token_passes(self):
        assert verify_subscription("subscribe", "tok", "tok") is True

    @pytest.mark.parametrize(
        "mode,token,expected",
        [("subscribe", "wrong", "tok"), ("unsubscribe", "tok", "tok"),
         ("subscribe", None, "tok"), ("subscribe", "tok", None)],
    )
    def test_anything_else_fails(self, mode, token, expected):
        assert verify_subscription(mode, token, expected) is False

    def test_endpoint_echoes_the_challenge(self, client, monkeypatch):
        from app.core.config import get_settings

        settings = get_settings()
        monkeypatch.setattr(settings, "whatsapp_verify_token", "my-verify-token")

        response = client.get(
            WEBHOOK,
            params={
                "hub.mode": "subscribe",
                "hub.verify_token": "my-verify-token",
                "hub.challenge": "1158201444",
            },
        )
        assert response.status_code == 200
        assert response.text == "1158201444"

    def test_endpoint_refuses_a_wrong_token(self, client, monkeypatch):
        from app.core.config import get_settings

        monkeypatch.setattr(get_settings(), "whatsapp_verify_token", "my-verify-token")
        response = client.get(
            WEBHOOK,
            params={"hub.mode": "subscribe", "hub.verify_token": "guess",
                    "hub.challenge": "123"},
        )
        assert response.status_code == 403


class TestPayloadParsing:
    def test_a_text_message_is_parsed(self):
        messages = parse_webhook(whatsapp_payload("EN8 round 28mm"))
        assert len(messages) == 1
        message = messages[0]
        assert message.wa_id == "919000000001"
        assert message.display_name == "Demo Buyer"
        assert message.text == "EN8 round 28mm"

    def test_an_image_message_carries_its_media_id_and_caption(self):
        payload = whatsapp_payload(
            None, message_type="image", media_id="MEDIA9", caption="please quote"
        )
        message = parse_webhook(payload)[0]
        assert message.message_type == "image"
        assert message.media_id == "MEDIA9"
        assert message.caption == "please quote"

    @pytest.mark.parametrize(
        "payload",
        [{}, {"entry": []}, {"entry": [{"changes": []}]},
         {"entry": [{"changes": [{"value": {}}]}]},
         {"entry": [{"changes": [{"value": {"messages": [{}]}}]}]}],
    )
    def test_malformed_payloads_return_nothing_rather_than_crashing(self, payload):
        """This parses input from the public internet. A crash would make Meta
        retry the same bad payload forever."""
        assert parse_webhook(payload) == []

    def test_delivery_receipts_are_parsed_separately(self):
        payload = {
            "entry": [{"changes": [{"value": {"statuses": [
                {"id": "wamid.OUT1", "status": "delivered"}
            ]}}]}]
        }
        assert parse_statuses(payload) == [
            {"wa_message_id": "wamid.OUT1", "status": "delivered"}
        ]


class TestInboundEnquiry:
    def test_a_message_becomes_an_enquiry(self, client, db, whatsapp, material_rates):
        response = client.post(WEBHOOK, json=whatsapp_payload())
        assert response.status_code == 200

        rfq = db.query(RFQ).one()
        assert rfq.source_type.value == "whatsapp"
        assert "EN8" in rfq.raw_text
        # Extraction ran, so it is waiting for a person - not auto-approved.
        assert rfq.status.value == "needs_review"

    def test_the_customer_gets_an_acknowledgement(self, client, db, whatsapp):
        client.post(WEBHOOK, json=whatsapp_payload())
        assert len(whatsapp.sent) == 1
        to, body = whatsapp.sent[0]
        assert to == "919000000001"
        assert "RFQ-" in body

    def test_the_reply_reflects_back_what_was_understood(self, client, db, whatsapp):
        client.post(WEBHOOK, json=whatsapp_payload())
        body = whatsapp.sent[0][1]
        assert "EN8" in body
        assert "Round" in body
        assert "h9" in body

    def test_the_reply_never_contains_a_price(self, client, db, whatsapp, material_rates):
        """The rule this whole module exists to enforce.

        A number sent over WhatsApp reads as a commitment from the company, it
        arrives with no context, and it cannot be taken back.
        """
        client.post(WEBHOOK, json=whatsapp_payload())
        body = whatsapp.sent[0][1].lower()
        for forbidden in ("₹", "rs.", "inr", "per kg", "/kg", "price", "rate", "cost", "quote you"):
            assert forbidden not in body, f"the automatic reply mentioned {forbidden!r}"

    def test_a_contact_is_created_with_the_profile_name(self, client, db, whatsapp):
        client.post(WEBHOOK, json=whatsapp_payload())
        contact = db.query(WhatsAppContact).one()
        assert contact.wa_id == "919000000001"
        assert contact.display_name == "Demo Buyer"
        # Never guessed from the phone number.
        assert contact.customer_id is None

    def test_both_messages_are_stored(self, client, db, whatsapp):
        client.post(WEBHOOK, json=whatsapp_payload())
        messages = db.query(WhatsAppMessage).order_by(WhatsAppMessage.id).all()
        assert len(messages) == 2
        assert messages[0].direction is MessageDirection.INBOUND
        assert messages[1].direction is MessageDirection.OUTBOUND

    def test_the_inbound_message_links_to_the_enquiry_it_created(self, client, db, whatsapp):
        client.post(WEBHOOK, json=whatsapp_payload())
        inbound = db.query(WhatsAppMessage).filter(
            WhatsAppMessage.direction == MessageDirection.INBOUND
        ).one()
        assert inbound.rfq_id is not None

    def test_the_enquiry_is_audited(self, client, db, whatsapp):
        from app.models import AuditLog

        client.post(WEBHOOK, json=whatsapp_payload())
        actions = {entry.action.value for entry in db.query(AuditLog).all()}
        assert "whatsapp_inbound" in actions
        assert "whatsapp_outbound" in actions


class TestDuplicateDelivery:
    def test_the_same_message_twice_creates_one_enquiry(self, client, db, whatsapp):
        """Meta retries a webhook until it gets a 200. Without deduplication one
        enquiry becomes several."""
        payload = whatsapp_payload()
        assert client.post(WEBHOOK, json=payload).status_code == 200
        assert client.post(WEBHOOK, json=payload).status_code == 200

        assert db.query(RFQ).count() == 1
        assert len(whatsapp.sent) == 1

    def test_a_different_message_from_the_same_person_creates_another(self, client, db, whatsapp):
        client.post(WEBHOOK, json=whatsapp_payload(message_id="wamid.A"))
        client.post(
            WEBHOOK,
            json=whatsapp_payload("EN19 round 40mm x 6 mtr, 3 MT, h10", message_id="wamid.B"),
        )
        assert db.query(RFQ).count() == 2
        assert db.query(WhatsAppContact).count() == 1


class TestConversationalMessages:
    def test_a_greeting_does_not_create_an_enquiry(self, client, db, whatsapp):
        """Otherwise every 'hi' fills the review queue with an empty enquiry."""
        client.post(WEBHOOK, json=whatsapp_payload("Hi", message_id="wamid.HI"))
        assert db.query(RFQ).count() == 0
        assert "Send us your bright bar requirement" in whatsapp.sent[0][1]

    def test_a_very_short_message_is_asked_for_detail(self, client, db, whatsapp):
        client.post(WEBHOOK, json=whatsapp_payload("need bar", message_id="wamid.SHORT"))
        assert db.query(RFQ).count() == 0
        assert "Material grade" in whatsapp.sent[0][1]

    def test_a_real_enquiry_after_a_greeting_is_processed(self, client, db, whatsapp):
        client.post(WEBHOOK, json=whatsapp_payload("hello", message_id="wamid.1"))
        client.post(WEBHOOK, json=whatsapp_payload(message_id="wamid.2"))
        assert db.query(RFQ).count() == 1


class TestMediaMessages:
    def test_an_unreadable_image_still_creates_an_enquiry_from_its_caption(
        self, client, db, whatsapp
    ):
        """Mock mode cannot download media, which is the same path a real failed
        download takes. The customer's words must not be lost."""
        payload = whatsapp_payload(
            None, message_type="image", media_id="M1",
            caption="Please quote EN8 round 28mm x 3mtr, 5 MT",
            message_id="wamid.IMG",
        )
        client.post(WEBHOOK, json=payload)
        assert db.query(RFQ).count() == 1

    def test_an_image_with_no_caption_asks_for_details(self, client, db, whatsapp):
        payload = whatsapp_payload(
            None, message_type="image", media_id="M2", message_id="wamid.IMG2"
        )
        client.post(WEBHOOK, json=payload)
        assert "could not open it" in whatsapp.sent[0][1]

    def test_an_unsupported_type_gets_a_helpful_reply(self, client, db, whatsapp):
        payload = whatsapp_payload(
            None, message_type="audio", media_id="M3", message_id="wamid.AUD"
        )
        client.post(WEBHOOK, json=payload)
        assert "text, photos, PDFs" in whatsapp.sent[0][1]
        assert db.query(RFQ).count() == 0


class TestBlockedContacts:
    def test_a_blocked_number_is_recorded_but_not_acted_on(self, client, db, whatsapp):
        client.post(WEBHOOK, json=whatsapp_payload(message_id="wamid.FIRST"))
        contact = db.query(WhatsAppContact).one()
        contact.is_blocked = True
        db.commit()
        whatsapp.sent.clear()

        client.post(WEBHOOK, json=whatsapp_payload(message_id="wamid.SECOND"))

        assert db.query(RFQ).count() == 1, "blocked contact created another enquiry"
        assert whatsapp.sent == [], "replied to a blocked contact"
        # The message is still stored, so the record stays complete.
        assert db.query(WhatsAppMessage).filter(
            WhatsAppMessage.wa_message_id == "wamid.SECOND"
        ).count() == 1


class TestWebhookBehaviour:
    def test_a_disabled_channel_returns_200_without_processing(
        self, client, db, whatsapp, monkeypatch
    ):
        """200 rather than an error, so Meta does not retry a channel we turned off."""
        from app.core.config import get_settings

        monkeypatch.setattr(get_settings(), "whatsapp_enabled", False)
        assert client.post(WEBHOOK, json=whatsapp_payload()).status_code == 200
        assert db.query(RFQ).count() == 0

    def test_live_mode_rejects_an_unsigned_request(self, client, db, whatsapp, monkeypatch):
        from app.core.config import WhatsAppMode, get_settings

        settings = get_settings()
        monkeypatch.setattr(settings, "whatsapp_mode", WhatsAppMode.LIVE)
        monkeypatch.setattr(settings, "whatsapp_app_secret", "the-secret")

        response = client.post(WEBHOOK, json=whatsapp_payload())
        assert response.status_code == 403
        assert db.query(RFQ).count() == 0

    def test_live_mode_accepts_a_correctly_signed_request(
        self, client, db, whatsapp, monkeypatch
    ):
        from app.core.config import WhatsAppMode, get_settings

        settings = get_settings()
        monkeypatch.setattr(settings, "whatsapp_mode", WhatsAppMode.LIVE)
        monkeypatch.setattr(settings, "whatsapp_app_secret", "the-secret")

        body = json.dumps(whatsapp_payload()).encode()
        signature = "sha256=" + hmac.new(b"the-secret", body, hashlib.sha256).hexdigest()

        response = client.post(
            WEBHOOK,
            content=body,
            headers={"Content-Type": "application/json", "X-Hub-Signature-256": signature},
        )
        assert response.status_code == 200
        assert db.query(RFQ).count() == 1

    def test_invalid_json_is_rejected_without_a_retry(self, client, whatsapp):
        response = client.post(
            WEBHOOK, content=b"not json", headers={"Content-Type": "application/json"}
        )
        assert response.status_code == 400

    def test_a_delivery_receipt_updates_the_message(self, client, db, whatsapp):
        client.post(WEBHOOK, json=whatsapp_payload())
        outbound = db.query(WhatsAppMessage).filter(
            WhatsAppMessage.direction == MessageDirection.OUTBOUND
        ).one()

        client.post(WEBHOOK, json={"entry": [{"changes": [{"value": {"statuses": [
            {"id": outbound.wa_message_id, "status": "delivered"}
        ]}}]}]})
        db.refresh(outbound)
        assert outbound.status is MessageStatus.DELIVERED


class TestInbox:
    @pytest.fixture
    def conversation(self, client, db, whatsapp):
        client.post(WEBHOOK, json=whatsapp_payload())
        return db.query(WhatsAppContact).one()

    def test_contacts_are_listed(self, client, conversation, sales_user, auth_headers):
        rows = client.get(
            "/api/v1/whatsapp/contacts", headers=auth_headers(sales_user)
        ).json()
        assert len(rows) == 1
        assert rows[0]["display_name"] == "Demo Buyer"
        assert rows[0]["message_count"] == 2

    def test_a_conversation_returns_its_full_history(
        self, client, conversation, sales_user, auth_headers
    ):
        body = client.get(
            f"/api/v1/whatsapp/contacts/{conversation.id}", headers=auth_headers(sales_user)
        ).json()
        assert len(body["messages"]) == 2
        assert body["messages"][0]["direction"] == "inbound"
        assert body["messages"][0]["rfq_number"].startswith("RFQ-")

    def test_staff_can_send_a_message(
        self, client, conversation, whatsapp, sales_user, auth_headers
    ):
        response = client.post(
            f"/api/v1/whatsapp/contacts/{conversation.id}/send",
            headers=auth_headers(sales_user),
            json={"body": "Your quotation is ready, sending it now."},
        )
        assert response.status_code == 200
        assert whatsapp.sent[-1][1].startswith("Your quotation is ready")

    def test_a_viewer_cannot_send(self, client, conversation, viewer_user, auth_headers):
        response = client.post(
            f"/api/v1/whatsapp/contacts/{conversation.id}/send",
            headers=auth_headers(viewer_user),
            json={"body": "hello"},
        )
        assert response.status_code == 403

    def test_sending_outside_the_24_hour_window_is_refused_with_an_explanation(
        self, client, db, conversation, sales_user, auth_headers
    ):
        """WhatsApp only allows a free-form reply within 24 hours. Explaining
        that is far better than surfacing Meta's error code 131047."""
        from datetime import datetime, timedelta, timezone

        conversation.last_inbound_at = datetime.now(timezone.utc) - timedelta(hours=30)
        db.commit()

        response = client.post(
            f"/api/v1/whatsapp/contacts/{conversation.id}/send",
            headers=auth_headers(sales_user),
            json={"body": "still there?"},
        )
        assert response.status_code == 422
        assert "24-hour" in response.json()["error"]["message"]

    def test_linking_a_customer_is_a_human_decision(
        self, client, db, conversation, sales_user, auth_headers
    ):
        customer = client.post(
            "/api/v1/customers",
            headers=auth_headers(sales_user),
            json={"company_name": "DEMO Buyer Industries"},
        ).json()

        body = client.patch(
            f"/api/v1/whatsapp/contacts/{conversation.id}/customer",
            headers=auth_headers(sales_user),
            json={"customer_id": customer["id"]},
        ).json()
        assert body["customer_name"] == "DEMO Buyer Industries"

    def test_blocking_a_contact(self, client, conversation, sales_user, auth_headers):
        body = client.patch(
            f"/api/v1/whatsapp/contacts/{conversation.id}/block",
            headers=auth_headers(sales_user),
            json={"is_blocked": True, "notes": "spam"},
        ).json()
        assert body["is_blocked"] is True

    def test_status_reports_the_mode_honestly(self, client, sales_user, auth_headers):
        body = client.get(
            "/api/v1/whatsapp/status", headers=auth_headers(sales_user)
        ).json()
        assert body["mode"] == "mock"
        assert "nothing is sent" in body["note"]
        assert body["webhook_path"].endswith("/whatsapp/webhook")

    def test_the_inbox_requires_authentication(self, client, conversation):
        assert client.get("/api/v1/whatsapp/contacts").status_code == 401
