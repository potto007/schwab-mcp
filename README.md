# Schwab Model Context Protocol Server

The **Schwab Model Context Protocol (MCP) Server** connects your Schwab account to LLM-based applications (like Claude Desktop or other MCP clients), allowing them to retrieve market data, check account status, and (optionally) place orders under your supervision.

## Features

*   **Market Data**: Real-time quotes, price history, option chains, and market movers.
*   **Account Management**: View balances, positions, and transactions.
*   **Trading**: comprehensive support for equities and options, including complex strategies (OCO, Bracket).
*   **Safety First**: Critical actions (like trading) are gated behind a **Discord approval workflow** by default.
*   **LLM Integration**: Designed specifically for Agentic AI workflows.

## Quick Start

### Prerequisites

*   Python 3.10 or higher
*   [uv](https://github.com/astral-sh/uv) (recommended) or `pip`
*   A Schwab Developer App Key and Secret (from the [Schwab Developer Portal](https://developer.schwab.com/))

### Installation

For most users, installing via `uv tool` or `pip` is easiest:

```bash
# Using uv (recommended for isolation)
uv tool install 'schwab-mcp[ta] @ git+https://github.com/jkoelker/schwab-mcp.git'

# Using pip
pip install 'schwab-mcp[ta] @ git+https://github.com/jkoelker/schwab-mcp.git'
```

The `ta` extra installs pandas and pandas-ta-classic for the technical-analysis
tools (SMA, RSI, ...). Without it those tools are skipped at startup with a
warning; pass `--no-technical-tools` to run without them deliberately. Add the
`signal` extra (`schwab-mcp[ta,signal]`) for Signal approvals.

Pass secrets through environment variables (or `schwab-mcp save-credentials`)
rather than command-line flags, which are visible to other local users in
`ps` and end up in shell history:

```bash
export SCHWAB_CLIENT_ID=YOUR_KEY
export SCHWAB_CLIENT_SECRET=YOUR_SECRET
export SCHWAB_MCP_DISCORD_TOKEN=BOT_TOKEN   # only for Discord approvals
```

### Authentication

Before running the server, you must authenticate with Schwab to generate a token file.

```bash
# If installed via uv tool or pip (with SCHWAB_CLIENT_ID / SCHWAB_CLIENT_SECRET exported)
schwab-mcp auth --callback-url https://127.0.0.1:8182

# If running from source
uv run schwab-mcp auth --callback-url https://127.0.0.1:8182
```

This will open a browser window for you to log in to Schwab. Once complete, a token will be saved to `~/.local/share/schwab-mcp/token.yaml`.

If no browser on this machine can reach the callback (for example when logging in from a phone), run `schwab-mcp auth --manual`. It prints the authorization URL; open it on any device, sign in, then paste the full URL from the address bar after the redirect fails to load. Paste it quickly: Schwab's code expires in about 30 seconds.

### Running the Server

Start the MCP server to expose the tools to your MCP client.

```bash
# Credentials come from SCHWAB_CLIENT_ID / SCHWAB_CLIENT_SECRET (see above).

# Basic Read-Only Mode (Safest)
schwab-mcp server

# Streamable HTTP (for reverse proxies / remote MCP connectors)
schwab-mcp server --http --host 127.0.0.1 --port 8000

# With Trading Enabled (Requires Discord Approval and trading limits;
# token from SCHWAB_MCP_DISCORD_TOKEN)
schwab-mcp server \
  --discord-channel-id CHANNEL_ID \
  --discord-approver YOUR_USER_ID \
  --max-order-value 2500 \
  --max-daily-orders 5

# Or approve over Signal instead (requires a local bbernhard/signal-cli-rest-api
# daemon running in MODE=json-rpc or json-rpc-native; other modes cannot
# stream replies and silently consume them)
schwab-mcp server \
  --signal-account +15555550100 \
  --signal-approver +15555550199 \
  --max-order-value 2500 \
  --max-daily-orders 5
```

Default transport is **stdio** (Claude Desktop and most local MCP clients).
Use `--http` for FastMCP streamable-http when fronting the server with a
gateway or remote connector (MCP endpoint is `/mcp` on the bound host:port).

> **HTTP mode has no client authentication.** Anyone who can reach the port can
> read your accounts. The server therefore refuses a non-loopback `--host`
> unless you pass `--http-allow-remote`, and refuses `--http` together with
> `--jesus-take-the-wheel` outright. Keep the `127.0.0.1` default and put an
> authenticating reverse proxy in front; use `--http-allow-remote` only when
> that proxy is the sole route to the port (for example a container whose
> published port only the proxy can reach).

> **Trading limits are required.** Write tools are enabled only when both
> `--max-order-value` and `--max-daily-orders` are set (any write mode,
> including `--jesus-take-the-wheel`); otherwise the server refuses to start.
> Every order is checked against fresh market quotes for each leg before the
> reviewer is asked, and again just before it is sent: its estimated value
> must not exceed the max. Shares count at the higher of the order price and
> the market, so a sell or stop far from the market is valued at the market;
> a long option counts its premium times 100; a short option counts its
> strike plus premium times 100 (a short call at least its underlying's quote
> plus premium, so it also needs a quote for the option's root symbol), unless
> it is matched with a long option of the same underlying, expiry, type and
> quantity, when the spread counts its strike width plus the long premium.
> Composites count conservatively: a triggered order adds its stages, so a
> bracket counts as its entry plus its largest exit, and a one-cancels-other
> counts its largest branch. Schwab's preview order value can only raise the
> figure. An order with a leg that has no market quote, or whose value cannot
> be determined, is refused. The effective limits are printed to stderr at
> startup, and a symbol allowlist that is given but lists no symbols refuses
> to start. The daily cap counts placements and replacements sent to Schwab per
> US/Eastern day in `daily-orders.json` (0600) in the data directory, so it
> survives a restart and is shared by every server process using that
> directory; cancellations are not counted, and a denied or expired approval
> does not use a slot. A refused order leaves its preview usable.
> `--max-order-quantity` and `--allowed-symbol` are optional extra limits.

> **Note**: For trading capabilities, you must set up an approval backend: either a Discord bot (see [Discord Setup Guide](docs/discord-setup.md)) or Signal via a local [signal-cli REST daemon](https://github.com/bbernhard/signal-cli-rest-api) running in `MODE=json-rpc` (or `json-rpc-native`). Configure either backend, not both. (The `signal` extra declares the websockets dependency explicitly; a default install already includes it transitively.)

## Configuration

You can configure the server using CLI flags or Environment Variables.

| Flag | Env Variable | Description |
|------|--------------|-------------|
| `--client-id` | `SCHWAB_CLIENT_ID` | **Required**. Schwab App Key. |
| `--client-secret` | `SCHWAB_CLIENT_SECRET` | **Required**. Schwab App Secret. |
| `--callback-url` | `SCHWAB_CALLBACK_URL` | Redirect URL (default: `https://127.0.0.1:8182`). |
| `--base-url` | `SCHWAB_BASE_URL` | Schwab API base URL (default: `https://api.schwabapi.com`). Must be `https`, except for a loopback host. |
| `--signal-api-url` | `SCHWAB_MCP_SIGNAL_API_URL` | signal-cli REST daemon URL (default: `http://127.0.0.1:8080`). Must be loopback unless `--signal-allow-remote` is set: the daemon API is unauthenticated, so whatever answers there can approve trades. |
| `--signal-allow-remote` | N/A | Allow a non-loopback `--signal-api-url`. |
| `--token-path` | N/A | Path to save/load token (default: `~/.local/share/...`). |
| `--http` | N/A | Use streamable-http transport instead of stdio. |
| `--host` | `MCP_HOST` | Bind address when using `--http` (default: `127.0.0.1`). Non-loopback values are refused without `--http-allow-remote`. |
| `--http-allow-remote` | N/A | Allow `--http` on a non-loopback `--host`. Only behind an authenticating proxy. |
| `--port` | `MCP_PORT` | Bind port when using `--http` (default: `8000`). |
| `--jesus-take-the-wheel`| N/A | **DANGER**. Bypasses Discord approval for trades. |
| `--max-order-value` | `SCHWAB_MCP_MAX_ORDER_VALUE` | **Required for trading**. Largest estimated order value in dollars a write may send. |
| `--max-daily-orders` | `SCHWAB_MCP_MAX_DAILY_ORDERS` | **Required for trading**. Most orders (placements and replacements) sent per US/Eastern day, counted across restarts. |
| `--max-order-quantity` | `SCHWAB_MCP_MAX_ORDER_QUANTITY` | Optional. Largest quantity (shares or contracts) on any order leg. |
| `--allowed-symbol` | `SCHWAB_MCP_ALLOWED_SYMBOLS` | Optional. Equity symbols or option underlyings orders may trade. Repeat the flag, or comma-separate in the env var. |
| `--no-technical-tools` | N/A | Disables technical analysis tools (SMA, RSI, etc.). |
| `--json` | N/A | Returns JSON instead of formatted text (useful for some agents). Null/empty fields are stripped to reduce token usage. |

### Container Usage

A Docker/Podman image is available at `ghcr.io/jkoelker/schwab-mcp`.

The image runs as an unprivileged user (UID 1000) and reads its token from
`/home/schwab/.local/share/schwab-mcp`. `latest` tracks the newest release tag.

```bash
# SCHWAB_CLIENT_ID / SCHWAB_CLIENT_SECRET are passed through from your shell.
podman run --rm -it --userns=keep-id \
  --env SCHWAB_CLIENT_ID --env SCHWAB_CLIENT_SECRET \
  -v ~/.local/share/schwab-mcp:/home/schwab/.local/share/schwab-mcp \
  ghcr.io/jkoelker/schwab-mcp:latest server

# Docker: run as your own UID so the mounted 0600 token is readable.
docker run --rm -it --user "$(id -u):$(id -g)" \
  --env SCHWAB_CLIENT_ID --env SCHWAB_CLIENT_SECRET \
  -v ~/.local/share/schwab-mcp:/home/schwab/.local/share/schwab-mcp \
  ghcr.io/jkoelker/schwab-mcp:latest server
```

## Available Tools

The server provides a rich set of tools for LLMs.

### 📊 Market Data
| Tool | Description |
|------|-------------|
| `get_quotes` | Real-time quotes for symbols. |
| `get_market_hours` | Market open/close times. |
| `get_movers` | Top gainers/losers for an index. |
| `get_option_chain` | Standard option chain data. |
| `get_price_history_*` | Historical candles (minute, day, week). |

### 💼 Account Info
| Tool | Description |
|------|-------------|
| `get_accounts` | List linked accounts (pass `include_positions=True` for holdings). |
| `get_account` | Balances for one account by hash (pass `include_positions=True` for holdings). |
| `get_transactions` | History of trades and transfers. |
| `get_orders` | Status of open and filled orders. |

### 💸 Trading (Requires Approval)
Placing an order is two steps: preview it, then place it by ID. Every
`preview_*` tool builds the order and calls Schwab's preview API to return
the projected order details plus a `preview_id`; `place_previewed_order`
then submits that exact previewed order — no re-derivation from parameters,
so the LLM can't hallucinate a different order than what was reviewed.
Replacing an order uses the same safe flow: preview a complete single-leg
equity, option, or equity trailing-stop description with
`preview_replacement_order`, then call `replace_previewed_order` for the
bound target order.

| Tool | Description |
|------|-------------|
| `preview_equity_order` | Preview a stock/ETF buy or sell. |
| `preview_option_order` | Preview an option contract buy or sell. |
| `preview_bracket_order` | Preview an entry + take-profit + stop-loss order. Stop-loss exit type defaults to `STOP`; pass `loss_type` (`STOP`, `STOP_LIMIT`, or `LIMIT`) for a different exit, plus `loss_limit_price` when `loss_type` is `STOP_LIMIT`; the response's `resolved_leg_types` shows what was actually built. |
| `preview_replacement_order` | Preview a complete single-leg replacement for an existing order. |
| `place_previewed_order` | Place the exact order returned by a `preview_*` call, by `preview_id`. Requires approval. |
| `replace_previewed_order` | Replace the exact order bound to a replacement preview. Requires approval. |
| `cancel_order` | Cancel an open order. |

*(See full tool list in `src/schwab_mcp/tools/`)*

## Development

To contribute to this project:

```bash
# Clone and install dependencies
git clone https://github.com/jkoelker/schwab-mcp.git
cd schwab-mcp
uv sync

# Run tests
uv run pytest

# Format and Lint
uv run ruff format . && uv run ruff check .
```

### Mutation testing

Run a local mutation campaign with `make mutation` (two workers). The weekly
GitHub Actions workflow runs Sundays at 07:29 UTC and also supports manual
runs. CI limits the mutation step to 20 minutes and saves reports for 14 days;
surviving mutants are informational and do not fail the build by score.

## License

MIT License.
