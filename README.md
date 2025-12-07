# otel-mcp

MCP server for querying Prometheus metrics and Loki logs with OIDC authentication.

## Features

- Query Prometheus metrics (PromQL)
- Query Loki logs (LogQL)
- OIDC authentication (Authentik, Keycloak, Auth0, etc.)
- Service discovery (metrics, labels, log streams)

## Quick Start

### 1. Install

```bash
git clone <your-repo-url>
cd otel-mcp
uv sync
```

### 2. Configure

Create `.env`:

```bash
# Backends
PROMETHEUS_URL=http://localhost:9090
LOKI_URL=http://localhost:3100

# OIDC Authentication (optional)
MCP_AUTH_ENABLED=false
# MCP_OIDC_ISSUER=https://auth.company.com/application/o/otel-mcp/
# MCP_OIDC_CLIENT_ID=your-client-id
# MCP_OIDC_AUDIENCE=your-client-id
```

### 3. Run

```bash
uv run python -m src.server
```

## Available Tools

### Prometheus (5 tools)
- `query_prometheus` - Execute PromQL instant queries
- `query_prometheus_range` - Query metrics over time range
- `list_metrics` - List available metrics
- `list_label_values` - Get label values (discover services)
- `list_labels` - List all label names

### Loki (4 tools)
- `query_loki` - Execute LogQL queries
- `search_logs` - Simple log search with filters
- `list_log_labels` - List log stream labels
- `list_log_label_values` - Get log label values

## Authentication

### Setup OIDC Provider (Authentik example)

1. **Create OAuth2 Provider** in Authentik:
   - Type: OAuth2/OpenID Provider
   - Client Type: Confidential
   - Copy Client ID and Client Secret

2. **Update `.env`**:
   ```bash
   MCP_AUTH_ENABLED=true
   MCP_OIDC_ISSUER=https://your-authentik.com/application/o/otel-mcp/
   MCP_OIDC_CLIENT_ID=your-client-id
   MCP_OIDC_AUDIENCE=your-client-id
   ```

### Get Token

```bash
# Password grant
uv run python scripts/get_token.py \
  --issuer "https://auth.company.com/application/o/otel-mcp/" \
  --client-id "your-client-id" \
  --username "your-username" \
  --password "your-password" \
  --grant-type password

# Or set env vars
export OIDC_USERNAME="username"
export OIDC_PASSWORD="password"
uv run python scripts/get_token.py --grant-type password
```

### Use Token

Include `_auth_token` in tool calls:

```json
{
  "tool": "query_prometheus",
  "arguments": {
    "_auth_token": "eyJhbGci...",
    "query": "up"
  }
}
```

## Configuration Options

| Variable | Default | Description |
|----------|---------|-------------|
| `PROMETHEUS_URL` | `http://localhost:9090` | Prometheus endpoint |
| `LOKI_URL` | `http://localhost:3100` | Loki endpoint |
| `MCP_AUTH_ENABLED` | `false` | Enable OIDC auth |
| `MCP_OIDC_ISSUER` | - | OIDC provider URL |
| `MCP_OIDC_CLIENT_ID` | - | OAuth2 client ID |
| `MCP_OIDC_AUDIENCE` | - | Token audience (optional) |
| `LOG_LEVEL` | `INFO` | Logging level |
| `QUERY_TIMEOUT` | `30` | Query timeout (seconds) |

## Backend Authentication

Prometheus/Loki support Basic Auth and Bearer tokens:

```bash
# Basic Auth
PROMETHEUS_AUTH_TYPE=basic
PROMETHEUS_USERNAME=admin
PROMETHEUS_PASSWORD=secret

# Bearer Token
LOKI_AUTH_TYPE=bearer
LOKI_BEARER_TOKEN=your-token
```

## Example Queries

```bash
# List services
{"tool": "list_label_values", "arguments": {"label": "job"}}

# Query CPU usage
{"tool": "query_prometheus", "arguments": {"query": "rate(cpu_usage[5m])"}}

# Search error logs
{"tool": "search_logs", "arguments": {"search_text": "error", "start": "1h"}}
```

## License

MIT
