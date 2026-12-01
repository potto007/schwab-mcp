from __future__ import annotations

from types import SimpleNamespace
from typing import Any

import schwab.auth

from schwab_mcp import cli


def test_auth_command_uses_max_token_age(cli_auth_capture, cli_runner, tmp_path):
    """Pass the configured maximum token age to the authentication client."""
    captured: dict[str, Any] = cli_auth_capture
    token_file = tmp_path / "token.yaml"
    result = cli_runner.invoke(
        cli.cli,
        [
            "auth",
            "--token-path",
            str(token_file),
            "--client-id",
            "cid",
            "--client-secret",
            "secret",
        ],
        catch_exceptions=False,
    )

    assert result.exit_code == 0
    assert captured["token_path"] == str(token_file)
    assert captured["easy_client_kwargs"]["max_token_age"] == cli.TOKEN_MAX_AGE_SECONDS


def test_auth_command_returns_error_on_exception(
    monkeypatch,
    cli_auth_capture,
    cli_runner,
    tmp_path,
):
    """When easy_client raises, the auth command prints an error and exits 1."""

    def fake_easy_client(**kwargs: Any) -> object:
        """Raise the authentication failure used by this test."""
        raise RuntimeError("network unavailable")

    monkeypatch.setattr(cli.schwab_auth, "easy_client", fake_easy_client)

    token_file = tmp_path / "token.yaml"
    result = cli_runner.invoke(
        cli.cli,
        [
            "auth",
            "--token-path",
            str(token_file),
            "--client-id",
            "cid",
            "--client-secret",
            "secret",
        ],
    )

    assert "Authentication failed: network unavailable" in result.output
    assert result.exit_code == 1


def _manual_args(token_file: Any) -> list[str]:
    """Return the CLI arguments for a manual login."""
    return [
        "auth",
        "--manual",
        "--token-path",
        str(token_file),
        "--client-id",
        "cid",
        "--client-secret",
        "secret",
    ]


def test_auth_manual_exchanges_pasted_url(monkeypatch, cli_auth_capture, cli_runner, tmp_path):
    """--manual prints the authorization URL, reads the pasted URL and exchanges it."""
    captured: dict[str, Any] = cli_auth_capture
    context = SimpleNamespace(authorization_url="https://schwab.example/authorize?x=1")
    redirected = "https://127.0.0.1:8182/?code=abc&session=def"

    def fake_get_auth_context(client_id: str, callback_url: str, **kwargs: Any) -> object:
        """Capture the auth context request."""
        captured["context_args"] = (client_id, callback_url, kwargs)
        return context

    def fake_client_from_received_url(*args: Any, **kwargs: Any) -> object:
        """Capture the code exchange."""
        captured["exchange"] = (args, kwargs)
        return object()

    monkeypatch.setattr(schwab.auth, "get_auth_context", fake_get_auth_context)
    monkeypatch.setattr(schwab.auth, "client_from_received_url", fake_client_from_received_url)

    token_file = tmp_path / "token.yaml"
    result = cli_runner.invoke(cli.cli, _manual_args(token_file), input=redirected + "\n", catch_exceptions=False)

    assert result.exit_code == 0
    assert context.authorization_url in result.output
    assert f"Authentication successful! Token saved to: {token_file}" in result.output
    assert captured["context_args"] == (
        "cid",
        "https://127.0.0.1:8182",
        {"base_url": "https://api.schwabapi.com"},
    )
    args, kwargs = captured["exchange"]
    assert args[:4] == ("cid", "secret", context, redirected)
    assert args[4].__self__.path == str(token_file)
    assert args[4].__func__ is type(args[4].__self__).write
    assert kwargs["base_url"] == "https://api.schwabapi.com"
    assert "easy_client_kwargs" not in captured


def test_auth_manual_exits_1_when_exchange_fails(monkeypatch, cli_auth_capture, cli_runner, tmp_path):
    """A failing code exchange prints the standard error and exits 1."""

    def fake_client_from_received_url(*args: Any, **kwargs: Any) -> object:
        """Fail like an expired authorization code."""
        raise RuntimeError("code expired")

    monkeypatch.setattr(schwab.auth, "get_auth_context", lambda *a, **k: SimpleNamespace(authorization_url="u"))
    monkeypatch.setattr(schwab.auth, "client_from_received_url", fake_client_from_received_url)

    result = cli_runner.invoke(cli.cli, _manual_args(tmp_path / "token.yaml"), input="https://127.0.0.1:8182/?code=x\n")

    assert "Authentication failed: code expired" in result.output
    assert result.exit_code == 1


def test_auth_command_exits_1_for_disallowed_callback_host(cli_runner, tmp_path):
    """A real login-flow failure (non-loopback callback host) exits 1, not 0."""
    result = cli_runner.invoke(
        cli.cli,
        [
            "auth",
            "--client-id",
            "cid",
            "--client-secret",
            "secret",
            "--callback-url",
            "https://example.com:1",
            "--token-path",
            str(tmp_path / "token.yaml"),
        ],
    )

    assert "Disallowed hostname" in result.output
    assert result.exit_code == 1


def test_cli_main_entrypoint_delegates_to_cli_group(monkeypatch):
    """main() must call through to the cli() Click group (entry point contract)."""
    import schwab_mcp.cli as cli_module

    called: dict[str, Any] = {}

    def fake_cli_group():
        called["invoked"] = True
        return 0

    monkeypatch.setattr(cli_module, "cli", fake_cli_group)
    result = cli_module.main()

    assert called.get("invoked") is True
    assert result == 0
