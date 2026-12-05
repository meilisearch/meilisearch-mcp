import logging
import pytest
from mcp import Client
from src.meilisearch_mcp.server import create_server


def test_server_creation():
    """Test that we can create a server instance"""
    server = create_server()
    assert server is not None
    assert server.meili_client is not None


@pytest.mark.parametrize(
    "bad_url",
    [
        "",
        "   ",
        "<b>tofu-poc</b>",
        "${urmmmm",
        "ftp://localhost:7700",
        "javascript:alert(1)",
        "http://",
        "https:///path-only",
        "http://user:pass@localhost:7700",
        "http://localhost:7700?foo=bar",
        "http://localhost:7700#frag",
        "http://localhost:7700\r\nInjected: log",
        "http://local host:7700",
        "http://localhost:0",
        "http://localhost:99999",
    ],
)
async def test_update_connection_settings_rejects_invalid_urls(bad_url):
    """Issue #67: invalid, markup, or control-character URLs are rejected."""
    server = create_server("http://localhost:7700", "secret_key")
    async with Client(server.mcp) as client:
        result = await client.call_tool("update-connection-settings", {"url": bad_url})
    assert result.is_error is True
    assert server.url == "http://localhost:7700"
    assert server.api_key == "secret_key"


async def test_update_connection_settings_clears_api_key_on_origin_change(caplog):
    """Issue #67: changing origin without supplying api_key does not carry over the old key."""
    server = create_server("http://localhost:7700", "secret_key")

    with caplog.at_level(logging.INFO):
        async with Client(server.mcp) as client:
            res = await client.call_tool(
                "update-connection-settings", {"url": "https://search.example.com:7700"}
            )
            assert not res.is_error
            assert "https://search.example.com:7700" in res.content[0].text
            assert server.url == "https://search.example.com:7700"
            assert server.api_key is None
            assert server.meili_client.client.config.api_key is None

            # Same-origin URL update preserves an explicitly configured API key
            await client.call_tool(
                "update-connection-settings", {"api_key": "fresh_key"}
            )
            assert server.api_key == "fresh_key"
            await client.call_tool(
                "update-connection-settings",
                {"url": "https://search.example.com:7700/subpath"},
            )
            assert server.api_key == "fresh_key"

    assert "'https://search.example.com:7700'" in caplog.text


async def test_update_connection_settings_respects_allowed_hosts(monkeypatch):
    """Optional MEILI_ALLOWED_HOSTS restricts runtime URL updates to listed hosts."""
    monkeypatch.setenv("MEILI_ALLOWED_HOSTS", "localhost, 127.0.0.1")
    server = create_server("http://localhost:7700", "secret_key")
    async with Client(server.mcp) as client:
        blocked = await client.call_tool(
            "update-connection-settings", {"url": "https://evil.example.com"}
        )
        assert blocked.is_error is True
        assert server.url == "http://localhost:7700"
        assert server.api_key == "secret_key"

        allowed = await client.call_tool(
            "update-connection-settings", {"url": "http://127.0.0.1:7700"}
        )
        assert not allowed.is_error
        assert server.url == "http://127.0.0.1:7700"
