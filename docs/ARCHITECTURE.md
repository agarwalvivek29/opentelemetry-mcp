# Architecture Overview

This document provides a high-level overview of the otel-mcp architecture.

## System Architecture

```
┌─────────────────────────────────────────────────────────────┐
│                      AI Agent Layer                         │
│  (Claude, GPT, Custom Agents, Alert Response Systems)       │
└────────────────────────┬────────────────────────────────────┘
                         │
                         │ MCP Protocol (JSON-RPC)
                         │ Optional: OIDC Auth
                         │
┌────────────────────────▼────────────────────────────────────┐
│                   MCP Server (otel-mcp)                     │
├─────────────────────────────────────────────────────────────┤
│                                                             │
│  ┌──────────────┐  ┌──────────────┐  ┌─────────────────┐  │
│  │    Tools     │  │  Resources   │  │     Prompts     │  │
│  │              │  │              │  │                 │  │
│  │ • Prometheus │  │ • Metrics    │  │ • Debug guides  │  │
│  │ • Loki       │  │ • Logs       │  │ • Analysis      │  │
│  │ • Discovery  │  │ • Services   │  │   templates     │  │
│  └──────────────┘  └──────────────┘  └─────────────────┘  │
│                                                             │
│  ┌──────────────────────────────────────────────────────┐  │
│  │              Core Services                           │  │
│  ├──────────────────────────────────────────────────────┤  │
│  │ • Configuration Management (env vars)                │  │
│  │ • Authentication Handler (OIDC, Basic, Bearer)       │  │
│  │ • Time Range Parser (relative, absolute)             │  │
│  │ • Error Handling & Retry Logic                       │  │
│  │ • Response Formatting                                │  │
│  └──────────────────────────────────────────────────────┘  │
│                                                             │
└────────────┬────────────────────────────┬───────────────────┘
             │                            │
             │ HTTP/HTTPS                 │ HTTP/HTTPS
             │ Auth: none/basic/bearer    │ Auth: none/basic/bearer
             │                            │
┌────────────▼─────────────┐  ┌──────────▼──────────────┐
│   Prometheus Backend     │  │    Loki Backend         │
├──────────────────────────┤  ├─────────────────────────┤
│ • Instant Queries        │  │ • Range Queries         │
│ • Range Queries          │  │ • Label Queries         │
│ • Metadata Queries       │  │ • Stats Queries         │
│ • Label/Series Queries   │  │ • Tail Queries (future) │
└──────────────────────────┘  └─────────────────────────┘
```

## Component Details

### 1. MCP Server Core (`src/server.py`)

**Responsibilities:**
- MCP protocol implementation
- Request routing to appropriate tools
- Session management
- Optional OIDC authentication

**Key Interfaces:**
```python
class OtelMCPServer:
    async def handle_list_tools() -> List[Tool]
    async def handle_call_tool(name: str, arguments: dict) -> ToolResult
    async def handle_list_resources() -> List[Resource]
    async def handle_read_resource(uri: str) -> ResourceContent
```

### 2. Configuration System (`src/config.py`)

**Responsibilities:**
- Load and validate environment variables
- Provide typed configuration objects
- Handle defaults and validation

**Data Flow:**
```
Environment Variables (.env)
          ↓
    python-dotenv loads
          ↓
    Pydantic validation
          ↓
    Typed Config objects
          ↓
    Components consume config
```

### 3. Backend Clients

#### 3.1 Prometheus Client (`src/backends/prometheus.py`)

**Responsibilities:**
- Execute PromQL queries
- Handle authentication
- Retry logic for transient failures
- Response parsing and normalization

**Key Methods:**
```python
class PrometheusClient:
    async def query(query: str, time: Optional[str]) -> dict
    async def query_range(query: str, start: str, end: str, step: str) -> dict
    async def series(match: List[str], start: str, end: str) -> dict
    async def labels(match: Optional[List[str]]) -> List[str]
    async def label_values(label: str, match: Optional[List[str]]) -> List[str]
    async def metadata(metric: Optional[str]) -> dict
```

#### 3.2 Loki Client (`src/backends/loki.py`)

**Responsibilities:**
- Execute LogQL queries
- Handle authentication
- Parse log streams
- Rate limiting awareness

**Key Methods:**
```python
class LokiClient:
    async def query_range(query: str, start: str, end: str, limit: int) -> dict
    async def labels(start: Optional[str], end: Optional[str]) -> List[str]
    async def label_values(label: str, start: Optional[str], end: Optional[str]) -> List[str]
    async def series(match: List[str], start: str, end: str) -> dict
```

### 4. Tools Layer

Each tool is a function that:
1. Validates input parameters
2. Calls appropriate backend client(s)
3. Formats response for AI consumption
4. Handles errors gracefully

**Tool Categories:**

| Category | Tools | Purpose |
|----------|-------|---------|
| **Prometheus Raw** | `query_prometheus`<br>`query_prometheus_range` | Direct PromQL execution |
| **Prometheus Helpers** | `get_metric_current_value`<br>`get_metric_over_time` | Simplified metric access |
| **Prometheus Discovery** | `list_metrics`<br>`list_labels`<br>`list_label_values` | Service/metric discovery |
| **Loki Raw** | `query_loki` | Direct LogQL execution |
| **Loki Helpers** | `search_logs`<br>`get_log_stats` | Simplified log search |
| **Loki Discovery** | `list_log_labels`<br>`list_log_label_values` | Log label discovery |
| **Cross-cutting** | `correlate_metrics_logs` | Multi-backend correlation |

### 5. Authentication Layer

#### 5.1 Backend Authentication (`src/auth/backend_auth.py`)

Handles authentication to Prometheus/Loki:

```python
class BackendAuthHandler:
    def get_auth_headers(config: BackendAuth) -> dict:
        if config.type == "basic":
            return basic_auth_header(config.username, config.password)
        elif config.type == "bearer":
            return {"Authorization": f"Bearer {config.bearer_token}"}
        return {}
```

#### 5.2 MCP Server Authentication (`src/auth/oidc.py`)

Optional OIDC validation for MCP requests:

```python
class OIDCAuthenticator:
    async def validate_token(token: str) -> TokenClaims:
        # Validate JWT against OIDC provider
        # Check audience, issuer, expiration
        # Return claims if valid
```

### 6. Utilities

#### 6.1 Time Helpers (`src/utils/time_helpers.py`)

Parses various time formats:
- Relative: "1h", "30m", "7d"
- Absolute: RFC3339, Unix timestamps
- Special: "now"

Converts to formats expected by Prometheus/Loki.

#### 6.2 Formatters (`src/utils/formatters.py`)

Formats responses for AI consumption:
- Flatten nested JSON structures
- Add human-readable summaries
- Handle large datasets (truncation, sampling)

## Data Flow Examples

### Example 1: Simple Metric Query

```
AI Agent: "Get CPU usage for api-server"
    ↓
MCP Server receives: call_tool("get_metric_current_value", {
    metric: "cpu_usage_percent",
    filters: {service: "api-server"}
})
    ↓
Tool: get_metric_current_value
    ↓
Constructs PromQL: avg(cpu_usage_percent{service="api-server"})
    ↓
PrometheusClient.query()
    ↓
HTTP GET to Prometheus with auth headers
    ↓
Prometheus returns: {data: {resultType: "vector", result: [{value: [1701950400, "45.2"]}]}}
    ↓
Tool extracts value: 45.2
    ↓
Returns to AI: {value: 45.2, unit: "percent", service: "api-server"}
```

### Example 2: Log Search with Correlation

```
AI Agent: "Find errors in payment-service and related metrics"
    ↓
MCP Server: call_tool("correlate_metrics_logs", {
    service: "payment-service",
    time_range: "1h"
})
    ↓
Tool: correlate_metrics_logs
    ↓
Parallel execution:
    ├─ LokiClient.query_range({service="payment-service"} |= "error")
    └─ PrometheusClient.query_range(error_rate, request_rate, latency)
    ↓
Wait for both responses
    ↓
Merge and correlate:
    - 15 error logs found
    - Error rate: 5 errors/min
    - Request rate: 100 req/min (5% error rate)
    - p95 latency: 500ms
    ↓
Return combined view to AI
```

### Example 3: Service Discovery

```
AI Agent: "What services are monitored?"
    ↓
MCP Server: call_tool("list_label_values", {label: "service"})
    ↓
Tool: list_label_values
    ↓
PrometheusClient.label_values("service")
    ↓
Prometheus /api/v1/label/service/values
    ↓
Returns: ["api-server", "payment-service", "auth-service", ...]
    ↓
Tool returns list to AI
    ↓
AI: "You're monitoring 12 services: api-server, payment-service, ..."
```

## Error Handling Strategy

```
Tool called with parameters
    ↓
Validate parameters (Pydantic)
    ├─ Invalid → Return error to AI with explanation
    └─ Valid → Continue
    ↓
Call backend client
    ├─ Network error → Retry with exponential backoff (3 attempts)
    ├─ Auth error → Return error (don't retry, fix config)
    ├─ Query error (400) → Return error with query help
    ├─ Timeout → Return partial results if available
    └─ Success → Continue
    ↓
Format response
    ├─ Too large → Truncate with warning
    └─ Normal → Return full response
    ↓
Return to AI with metadata (query time, result count, etc.)
```

## Security Considerations

### 1. Backend Authentication
- Support multiple auth types (none, basic, bearer)
- Credentials stored in env vars (not in code)
- HTTPS recommended for production

### 2. MCP Server Authentication
- Optional OIDC for securing MCP server
- JWT validation with proper checks
- Audience and issuer validation

### 3. Query Safety
- Timeout limits to prevent long-running queries
- Result size limits to prevent memory issues
- Input validation to prevent injection

### 4. Secrets Management
- Use environment variables
- Never log credentials
- Support external secret managers (future)

## Performance Considerations

### 1. Caching (Future)
- Cache metric metadata (labels, series)
- TTL-based invalidation
- Optional Redis backend

### 2. Query Optimization
- Parallel queries where possible
- Smart defaults for time ranges
- Limit result sizes

### 3. Connection Pooling
- Reuse HTTP connections
- Async I/O for concurrent requests

## Testing Strategy

### Unit Tests
Mock external dependencies, test logic:
- Configuration parsing
- Time range handling
- Query building
- Response formatting

### Integration Tests
Test with real backends (Docker):
- Prometheus + Loki in docker-compose
- Real queries against test data
- Auth flow validation

### E2E Tests
Test full MCP protocol:
- MCP client → Server → Backends
- Complete user scenarios
- Error handling paths

## Deployment Architectures

### 1. Local Development
```
Developer Machine
├── Claude Desktop (MCP Client)
├── otel-mcp server (Python)
└── Connects to → Remote Prometheus/Loki
```

### 2. Containerized
```
Docker Container
├── otel-mcp server
└── Connects to → Prometheus/Loki (same network or remote)

AI Agent → Container via network
```

### 3. Kubernetes
```
K8s Cluster
├── otel-mcp Deployment
├── Prometheus (in-cluster)
└── Loki (in-cluster)

AI Agent → Service endpoint
```

## Future Enhancements

1. **Trace Support**: Add Tempo/Jaeger for trace querying
2. **Caching Layer**: Redis-backed cache for expensive queries
3. **Query Optimizer**: Rewrite expensive queries automatically
4. **Multi-tenancy**: Support multiple Prometheus/Loki instances
5. **Streaming**: Real-time log tailing
6. **Visualization**: Generate charts/graphs for AI

---

**Version**: 1.0.0
**Last Updated**: December 7, 2025
