"""Normal-mode fields on the credential catalogue, and the shared connection
state (``services.credential_registry.provider_connection_state``).

Normal mode's Connectors grid lists every catalogue provider under its
``consumer_category`` and shows its short ``description``, a "by
{publisher}" line and a verified mark, so every provider must declare all
four, and every plugin credential needs a catalogue entry. ``connected``
answers "is this app usable right now": the same as ``stored`` unless a
provider declares a ``connected_check`` (WhatsApp's live pairing, the
IMAP/SMTP account's keys).
"""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from services import credential_registry as registry_module
from services.credential_registry import CredentialRegistry, connect_steps, provider_connection_state
from services.status_broadcaster import get_status_broadcaster

MAX_DESCRIPTION = 90
PRICING_JSON = Path(__file__).resolve().parents[1] / "config" / "pricing.json"


def booked_services() -> set:
    """The service names a plugin books its paid calls under: every service
    ``pricing.json`` prices, and treg, which books treg's own charge."""
    priced = json.loads(PRICING_JSON.read_text(encoding="utf-8"))["api"]
    return {name for name in priced if not name.startswith("_")} | {"treg"}


@pytest.fixture()
def registry() -> CredentialRegistry:
    reg = CredentialRegistry()
    yield reg


@pytest.fixture()
def whatsapp_slot():
    """Set / restore the WhatsApp plugin's live status slot."""
    status = get_status_broadcaster()._status
    had = "whatsapp" in status
    saved = status.get("whatsapp")

    def set_connected(connected: bool) -> None:
        status["whatsapp"] = {"connected": connected}

    yield set_connected
    if had:
        status["whatsapp"] = saved
    else:
        status.pop("whatsapp", None)


class FakeAuth:
    def __init__(self, keys=(), oauth=None):
        self.keys = set(keys)
        self.oauth = dict(oauth or {})

    async def has_valid_key(self, key: str) -> bool:
        return key in self.keys

    async def get_oauth_tokens(self, provider: str):
        return self.oauth.get(provider)


class TestCatalogueFields:
    def test_consumer_categories_are_ordered_apps_first_and_ai_last(self, registry):
        assert [c["key"] for c in registry.get_consumer_categories()] == [
            "messages",
            "organize",
            "business",
            "research",
            "language",
            "developer",
            "devices",
            "custom",
            "ai",
        ]

    def test_every_provider_is_listed_with_a_known_category_and_a_short_description(self, registry):
        """Home's Connectors page shows the whole catalogue, so a provider
        without these fields would silently go missing from it."""
        known = {c["key"] for c in registry.get_consumer_categories()}
        providers = registry.get_all_providers()
        assert providers
        for provider in providers:
            assert provider.get("consumer_category") in known, provider["id"]
            description = provider.get("description")
            assert isinstance(description, str) and 0 < len(description) <= MAX_DESCRIPTION, provider["id"]
            publisher = provider.get("publisher")
            assert isinstance(publisher, str) and publisher.strip(), provider["id"]
            assert isinstance(provider.get("verified"), bool), provider["id"]

    def test_a_card_listed_under_more_categories_names_known_ones(self, registry):
        """``also_consumer_categories`` lists the same card under more
        categories (TypeSafe's Jev under AI as well as Developer). Only
        ``consumer_category`` says what the provider counts as."""
        known = {c["key"] for c in registry.get_consumer_categories()}
        listed = [p for p in registry.get_all_providers() if "also_consumer_categories" in p]
        assert [p["id"] for p in listed] == ["typesafe"]
        for provider in listed:
            extra = provider["also_consumer_categories"]
            assert isinstance(extra, list) and extra and len(set(extra)) == len(extra), provider["id"]
            assert set(extra) <= known, provider["id"]
            assert provider["consumer_category"] not in extra, provider["id"]

    def test_a_connector_lists_usage_services_its_nodes_book_under(self, registry):
        """The API usage section adds up the rows of the services a connector
        lists, so a name nothing books under shows no usage. Google Workspace
        once listed ``google_workspace`` while its nodes booked ``gmail``,
        ``google_calendar`` and the rest."""
        booked = booked_services()
        listing = [provider for provider in registry.get_all_providers() if "usage_services" in provider]
        assert listing
        for provider in listing:
            services = provider["usage_services"]
            assert isinstance(services, list) and services, provider["id"]
            assert set(services) <= booked, provider["id"]

    def test_google_workspace_lists_the_service_of_each_of_its_nodes(self, registry):
        assert registry.get_provider("google")["usage_services"] == [
            "gmail",
            "google_calendar",
            "google_drive",
            "google_sheets",
            "google_tasks",
            "google_contacts",
        ]

    def test_every_connector_says_how_to_connect_it(self, registry):
        """An employee the owner asks reads these words out (connect_steps),
        so a connector without ``instructions`` would only be named. A model
        provider's page is its key field, and a built-in one connects to
        nothing."""
        for provider in registry.get_all_providers():
            if provider.get("category") == "ai" or (provider.get("connected_check") or {}).get("type") == "builtin":
                continue
            assert str(provider.get("instructions") or "").strip(), provider["id"]

    def test_the_steps_name_the_place_the_instructions_and_what_it_asks_for(self, registry):
        google_maps = registry.get_provider("google_maps")
        assert connect_steps("google_maps") == (
            f"Open {google_maps['name']} in Connectors. {google_maps['instructions']} "
            f"It asks for: {google_maps['fields'][0]['label']}."
        )
        # Nothing required: the page has a button, not a form.
        assert "It asks for" not in connect_steps("treg")
        assert connect_steps("not-in-the-catalogue") == ""

    def test_no_connector_uses_the_single_usage_service_key(self, registry):
        for provider in registry.get_all_providers():
            assert "usage_service" not in provider, provider["id"]

    def test_every_credential_class_has_a_catalogue_entry(self, registry):
        """A credential with no catalogue entry has no screen that can store
        its key, so the nodes that need it can never run (xAI, ElevenLabs
        and Deepgram once sat here)."""
        import nodes  # noqa: F401 - registers every credential class
        from services.plugin.credential import CREDENTIAL_REGISTRY

        # Deliberately not connectable, with the reason.
        not_listed = {
            # A user identity no node acts as yet; its OAuth app keys are
            # fields on the Discord entry.
            "discord_oauth",
            # Each custom MCP connector the owner adds is its own card
            # (McpConnectorCredential.catalogue_entries), added from the
            # Connectors page's Add, so no single entry stores one.
            "mcp",
        }
        # Plugin credentials only: test modules register stubs in the same
        # registry (test_connection_multipart's `multipart_stub`), and which
        # of them are loaded depends on what else the run collected.
        plugin_ids = {cid for cid, cls in CREDENTIAL_REGISTRY.items() if cls.__module__.startswith("nodes.")}
        assert plugin_ids, "no plugin credential registered"
        listed = {provider["id"] for provider in registry.get_all_providers()}
        assert plugin_ids - listed - not_listed == set()
        assert not_listed <= plugin_ids, "an exemption outlived its credential"

    def test_llm_providers_inherit_the_ai_category_and_deepl_is_a_language_service(self, registry):
        assert registry.get_provider("openai")["consumer_category"] == "ai"
        assert registry.get_provider("anthropic")["consumer_category"] == "ai"
        assert registry.get_provider("xai")["consumer_category"] == "ai"
        # DeepL extends the AI base but translates rather than chats.
        assert registry.get_provider("deepl")["consumer_category"] == "language"

    @pytest.mark.parametrize(
        ("pid", "category"),
        [
            ("whatsapp", "messages"),
            ("whatsapp_business", "messages"),
            ("telegram", "messages"),
            ("discord", "messages"),
            ("email_himalaya", "messages"),
            ("google", "organize"),
            ("microsoft", "organize"),
            ("stripe", "business"),
            ("ollama", "ai"),
            ("twitter", "messages"),
            ("brave_search", "research"),
            ("google_maps", "research"),
            ("elevenlabs", "language"),
            ("deepgram", "language"),
            ("github", "developer"),
            ("claude_code", "developer"),
            # TypeSafe's Jev is an AI provider but not a chat model.
            ("typesafe", "developer"),
            ("android_remote", "devices"),
            ("browser", "devices"),
            ("openai_compatible", "ai"),
        ],
    )
    def test_providers_are_listed_under_their_category(self, registry, pid, category):
        assert registry.get_provider(pid)["consumer_category"] == category

    def test_connected_checks_are_well_formed(self, registry):
        for provider in registry.get_all_providers():
            check = provider.get("connected_check")
            if not check:
                continue
            assert check["type"] in {"status", "api_keys", "builtin"}, provider["id"]
            if check["type"] == "status":
                assert check.get("key") and check.get("field"), provider["id"]
            elif check["type"] == "api_keys":
                assert check.get("keys"), provider["id"]

    def test_catalogue_payload_carries_consumer_categories(self, registry):
        assert registry.get_catalogue()["consumer_categories"] == registry.get_consumer_categories()

    def test_every_backend_icon_url_resolves(self, registry):
        """An ``icon_ref`` on a backend icon route must name something that
        route can serve, or the Connectors card shows a broken image (the
        IMAP/SMTP account once pointed at a credential class that does not
        exist)."""
        import re

        import nodes  # noqa: F401 - registers every node type and credential class
        from nodes._visuals import get_plugin_icon_path
        from services.plugin.credential import CREDENTIAL_REGISTRY

        for provider in registry.get_all_providers():
            ref = provider.get("icon_ref") or ""
            if match := re.fullmatch(r"/api/schemas/credentials/(\w+)/icon", ref):
                credential = CREDENTIAL_REGISTRY.get(match.group(1))
                assert credential is not None and credential.get_icon_path() is not None, provider["id"]
            elif match := re.fullmatch(r"/api/schemas/nodes/(\w+)/icon", ref):
                assert get_plugin_icon_path(match.group(1)) is not None, provider["id"]


class TestProviderConnectionState:
    async def test_api_key_provider(self, registry):
        state = await provider_connection_state(registry.get_provider("openai"), FakeAuth(keys={"openai"}))
        assert state["stored"] is True and state["connected"] is True
        state = await provider_connection_state(registry.get_provider("openai"), FakeAuth())
        assert state["stored"] is False and state["connected"] is False

    async def test_the_web_browser_needs_nothing_connected(self, registry):
        """Its panel manages optional login profiles; an employee that uses
        the browser must never be blocked from starting for want of one."""
        state = await provider_connection_state(registry.get_provider("browser"), FakeAuth())
        assert state["stored"] is True and state["connected"] is True

    async def test_email_account_is_stored_and_connected_only_with_both_keys(self, registry):
        provider = registry.get_provider("email_himalaya")
        state = await provider_connection_state(provider, FakeAuth(keys={"email_address"}))
        assert state == {"stored": False, "connected": False, "account_label": None, "sourceSupported": False, "sourceRequired": False}
        state = await provider_connection_state(provider, FakeAuth(keys={"email_address", "email_password"}))
        assert state["stored"] is True and state["connected"] is True

    async def test_whatsapp_connected_follows_the_live_pairing(self, registry, whatsapp_slot):
        provider = registry.get_provider("whatsapp")
        auth = FakeAuth(oauth={"whatsapp": {"name": "Shop phone"}})
        whatsapp_slot(False)
        state = await provider_connection_state(provider, auth)
        assert state["stored"] is True
        assert state["connected"] is False
        whatsapp_slot(True)
        assert (await provider_connection_state(provider, auth))["connected"] is True

    async def test_telegram_stored_check_reads_the_bot_token(self, registry):
        provider = registry.get_provider("telegram")
        state = await provider_connection_state(provider, FakeAuth(keys={"telegram"}))
        assert state["stored"] is True and state["connected"] is True

    async def test_oauth_account_label(self, registry):
        state = await provider_connection_state(
            registry.get_provider("google"), FakeAuth(oauth={"google": {"email": "owner@example.com"}})
        )
        assert state["account_label"] == "owner@example.com"
        assert state["connected"] is True

    async def test_credential_extras_can_replace_stored_and_connected_follows(self, monkeypatch):
        class Extras:
            @classmethod
            async def catalogue_extras(cls):
                return {"stored": True, "endpoints": [{"slug": "home"}]}

        from services.plugin import credential as credential_module

        monkeypatch.setitem(credential_module.CREDENTIAL_REGISTRY, "fake_endpoints", Extras)
        state = await provider_connection_state({"id": "fake_endpoints", "kind": "apiKey"}, FakeAuth())
        assert state["stored"] is True
        assert state["connected"] is True
        assert state["endpoints"] == [{"slug": "home"}]


class TestLiveVersion:
    def test_pairing_changes_the_served_version(self, registry, whatsapp_slot):
        whatsapp_slot(False)
        before = registry.get_live_version()
        assert before == registry.get_live_version()
        whatsapp_slot(True)
        after = registry.get_live_version()
        assert after != before
        assert after.startswith(registry.get_version())

    def test_fingerprint_is_empty_without_status_checks(self):
        assert registry_module._status_fingerprint([{"id": "openai", "kind": "apiKey"}]) == ""
