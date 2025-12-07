# OpenTelemetry MCP Server - Technical Design

## 1. Project Overview

### 1.1 Purpose
A Python-based MCP (Model Context Protocol) server that provides AI agents with tooling to query Prometheus metrics and Loki logs. Enables intelligent investigation of alerts and issues in distributed systems.

### 1.2 Core Use Case
When alerts fire (from any source - Alertmanager, Grafana, etc.), AI agents can use this MCP server to:
- Query metrics from Prometheus to understand system state
- Search logs from Loki to find error patterns
- Correlate metrics and logs for root cause analysis
- Assist on-call engineers in troubleshooting

### 1.3 Design Principles
- **Backend Agnostic**: Don't care where alerts come from, just provide the tooling
- **Flexible Querying**: Support both raw queries (PromQL/LogQL) and high-level helpers
- **Discovery First**: AI should be able to discover what's available
- **Security Conscious**: Support various auth mechanisms
- **Simple Config**: Environment variables for easy deployment

## 2. Architecture

### 2.1 High-Level Architecture

```
┌─────────────────────┐
│   AI Agent/LLM      │ (Claude, GPT, etc.)
│   Alert Handler     │
└──────────┬──────────┘
           │
           │ MCP Protocol
           │ (OIDC Auth Optional)
           │
┌──────────▼──────────┐
│   MCP Server        │
│   (Python)          │
├─────────────────────┤
│ • Tools             │
│ • Resources         │
│ • Service Discovery │
└──────────┬──────────┘
           │
           ├─────────► Prometheus
           │           (Metrics, Auth Optional)
           │
           └─────────► Loki
                       (Logs, Auth Optional)
```

### 2.2 Component Structure

```
otel-mcp/
├── src/
│   ├── server.py              # MCP server entry point
│   ├── config.py              # Configuration from env vars
│   ├── auth/
│   │   ├── oidc.py           # OIDC auth for MCP server
│   │   └── backend_auth.py   # Auth handlers for backends
│   ├── backends/
│   │   ├── prometheus.py     # Prometheus client
│   │   └── loki.py           # Loki client
│   ├── tools/
│   │   ├── metrics_tools.py  # Prometheus query tools
│   │   ├── logs_tools.py     # Loki query tools
│   │   └── discovery_tools.py # Service discovery
│   ├── resources/
│   │   ├── metrics.py        # Metrics resources
│   │   └── logs.py           # Logs resources
│   └── utils/
│       ├── time_helpers.py   # Time range parsing
│       └── formatters.py     # Response formatting
├── tests/
│   ├── unit/
│   ├── integration/
│   └── fixtures/
├── requirements.txt
├── pyproject.toml
├── README.md
├── DESIGN.md
└── .env.example
```

## 3. Technology Stack

### 3.1 Core Dependencies

```
Python 3.10+
mcp                          # MCP SDK for Python
prometheus-api-client        # Prometheus querying
python-loki-client          # Loki querying (or requests-based)
pydantic                    # Config validation
python-dotenv               # Environment variables
authlib                     # OIDC authentication
httpx                       # Async HTTP client
tenacity                    # Retry logic
```

### 3.2 Development Dependencies

```
pytest
pytest-asyncio
pytest-mock
black
ruff
mypy
```

## 4. Configuration

### 4.1 Environment Variables

```bash
# Prometheus Configuration
PROMETHEUS_URL=http://localhost:9090
PROMETHEUS_AUTH_TYPE=none|basic|bearer
PROMETHEUS_USERNAME=admin              # if auth_type=basic
PROMETHEUS_PASSWORD=secret             # if auth_type=basic
PROMETHEUS_BEARER_TOKEN=token123       # if auth_type=bearer

# Loki Configuration
LOKI_URL=http://localhost:3100
LOKI_AUTH_TYPE=none|basic|bearer
LOKI_USERNAME=admin                    # if auth_type=basic
LOKI_PASSWORD=secret                   # if auth_type=basic
LOKI_BEARER_TOKEN=token123             # if auth_type=bearer

# MCP Server Security (Optional)
MCP_AUTH_ENABLED=false
MCP_OIDC_ISSUER=https://your-idp.com
MCP_OIDC_CLIENT_ID=otel-mcp-server
MCP_OIDC_AUDIENCE=otel-mcp

# Server Configuration
MCP_SERVER_NAME=otel-mcp
LOG_LEVEL=INFO
QUERY_TIMEOUT=30                       # seconds
MAX_QUERY_RESULTS=10000
DEFAULT_TIME_RANGE=1h
```

### 4.2 Configuration Validation

```python
# config.py
from pydantic import BaseSettings, HttpUrl, validator

class BackendAuth(BaseModel):
    type: Literal["none", "basic", "bearer"] = "none"
    username: Optional[str] = None
    password: Optional[str] = None
    bearer_token: Optional[str] = None

class PrometheusConfig(BaseModel):
    url: HttpUrl
    auth: BackendAuth
    timeout: int = 30

class LokiConfig(BaseModel):
    url: HttpUrl
    auth: BackendAuth
    timeout: int = 30

class OIDCConfig(BaseModel):
    enabled: bool = False
    issuer: Optional[HttpUrl] = None
    client_id: Optional[str] = None
    audience: Optional[str] = None

class Config(BaseSettings):
    prometheus: PrometheusConfig
    loki: LokiConfig
    mcp_auth: OIDCConfig
    server_name: str = "otel-mcp"
    log_level: str = "INFO"
    max_query_results: int = 10000
    default_time_range: str = "1h"
    
    class Config:
        env_file = ".env"
        env_nested_delimiter = "_"
```

## 5. MCP Tools

### 5.1 Prometheus Tools

#### 5.1.1 `query_prometheus`
Execute raw PromQL queries.

```python
{
  "name": "query_prometheus",
  "description": "Execute raw PromQL query against Prometheus",
  "parameters": {
    "query": "string (required) - PromQL query",
    "time": "string (optional) - Evaluation timestamp (RFC3339 or Unix)",
    "timeout": "string (optional) - Query timeout (e.g., '30s')"
  },
  "returns": "Raw JSON response from Prometheus"
}
```

**Example:**
```json
{
  "query": "rate(http_requests_total[5m])",
  "time": "2025-12-07T10:00:00Z"
}
```

#### 5.1.2 `query_prometheus_range`
Execute PromQL query over a time range.

```python
{
  "name": "query_prometheus_range",
  "description": "Execute PromQL query over time range",
  "parameters": {
    "query": "string (required) - PromQL query",
    "start": "string (optional) - Start time (RFC3339, Unix, or relative like '1h')",
    "end": "string (optional) - End time (RFC3339, Unix, or 'now')",
    "step": "string (optional) - Query resolution step (e.g., '15s')"
  },
  "returns": "Time series data in raw JSON"
}
```

**Example:**
```json
{
  "query": "up{job='api-server'}",
  "start": "1h",
  "end": "now",
  "step": "15s"
}
```

#### 5.1.3 `get_metric_current_value`
High-level helper to get current value of a metric.

```python
{
  "name": "get_metric_current_value",
  "description": "Get current value of a specific metric with optional filters",
  "parameters": {
    "metric": "string (required) - Metric name",
    "filters": "dict (optional) - Label filters {label: value}",
    "aggregation": "string (optional) - Aggregation function (avg, sum, min, max)"
  },
  "returns": "Current metric value(s)"
}
```

**Example:**
```json
{
  "metric": "cpu_usage_percent",
  "filters": {"service": "api-server", "env": "prod"},
  "aggregation": "avg"
}
```

#### 5.1.4 `get_metric_over_time`
High-level helper to get metric trends.

```python
{
  "name": "get_metric_over_time",
  "description": "Get metric values over time period with smart defaults",
  "parameters": {
    "metric": "string (required) - Metric name",
    "filters": "dict (optional) - Label filters",
    "time_range": "string (optional) - Time range (1h, 24h, 7d) [default: 1h]",
    "aggregation": "string (optional) - Aggregation function"
  },
  "returns": "Time series data"
}
```

#### 5.1.5 `list_metrics`
Discover available metrics.

```python
{
  "name": "list_metrics",
  "description": "List all available metrics in Prometheus",
  "parameters": {
    "prefix": "string (optional) - Filter metrics by prefix"
  },
  "returns": "List of metric names"
}
```

#### 5.1.6 `list_labels`
Get available label names.

```python
{
  "name": "list_labels",
  "description": "List all label names in Prometheus",
  "parameters": {
    "metric": "string (optional) - Get labels for specific metric"
  },
  "returns": "List of label names"
}
```

#### 5.1.7 `list_label_values`
Get values for a specific label.

```python
{
  "name": "list_label_values",
  "description": "Get all values for a specific label",
  "parameters": {
    "label": "string (required) - Label name (e.g., 'service', 'job')",
    "metric": "string (optional) - Filter to specific metric"
  },
  "returns": "List of label values"
}
```

### 5.2 Loki Tools

#### 5.2.1 `query_loki`
Execute raw LogQL queries.

```python
{
  "name": "query_loki",
  "description": "Execute raw LogQL query against Loki",
  "parameters": {
    "query": "string (required) - LogQL query",
    "limit": "int (optional) - Max number of logs [default: 100]",
    "start": "string (optional) - Start time",
    "end": "string (optional) - End time",
    "direction": "string (optional) - 'forward' or 'backward' [default: backward]"
  },
  "returns": "Raw JSON response with log lines"
}
```

**Example:**
```json
{
  "query": "{service=\"api-server\"} |= \"error\"",
  "limit": 100,
  "start": "1h"
}
```

#### 5.2.2 `search_logs`
High-level log search.

```python
{
  "name": "search_logs",
  "description": "Search logs with filters",
  "parameters": {
    "service": "string (optional) - Service/job name",
    "search_text": "string (optional) - Text to search for",
    "level": "string (optional) - Log level (error, warn, info, debug)",
    "time_range": "string (optional) - Time range [default: 1h]",
    "limit": "int (optional) - Max results [default: 100]"
  },
  "returns": "Filtered log lines"
}
```

**Example:**
```json
{
  "service": "api-server",
  "search_text": "timeout",
  "level": "error",
  "time_range": "30m"
}
```

#### 5.2.3 `get_log_stats`
Get log statistics (counts by level, etc.).

```python
{
  "name": "get_log_stats",
  "description": "Get aggregated log statistics",
  "parameters": {
    "service": "string (optional) - Service name",
    "time_range": "string (optional) - Time range [default: 1h]",
    "group_by": "string (optional) - Group by label (level, service, etc.)"
  },
  "returns": "Aggregated counts"
}
```

#### 5.2.4 `list_log_labels`
Discover available log labels.

```python
{
  "name": "list_log_labels",
  "description": "List all available log stream labels",
  "parameters": {},
  "returns": "List of label names"
}
```

#### 5.2.5 `list_log_label_values`
Get values for log labels.

```python
{
  "name": "list_log_label_values",
  "description": "Get all values for a specific log label",
  "parameters": {
    "label": "string (required) - Label name (e.g., 'service', 'level')"
  },
  "returns": "List of label values"
}
```

### 5.3 Cross-Cutting Tools

#### 5.3.1 `correlate_metrics_logs`
Find related metrics and logs.

```python
{
  "name": "correlate_metrics_logs",
  "description": "Get both metrics and logs for a service during time range",
  "parameters": {
    "service": "string (required) - Service name",
    "time_range": "string (optional) - Time range [default: 1h]",
    "include_metrics": "list (optional) - Specific metrics to fetch",
    "log_level": "string (optional) - Filter logs by level"
  },
  "returns": "Combined metrics and logs data"
}
```

## 6. MCP Resources

Resources provide read-only access to telemetry data via URIs.

### 6.1 Metrics Resources

```
otel://metrics/list
  - List all available metrics

otel://metrics/{metric_name}
  - Get metadata about a specific metric

otel://metrics/{metric_name}/current
  - Current value of metric

otel://metrics/{metric_name}/series?start=1h&end=now&filters={...}
  - Time series data for metric
```

### 6.2 Logs Resources

```
otel://logs/services
  - List all services sending logs

otel://logs/{service}?start=1h&limit=100
  - Recent logs from service

otel://logs/search?q={query}&start=1h
  - Search logs
```

## 7. Authentication & Authorization

### 7.1 Backend Authentication (Prometheus/Loki)

Support three modes per backend:

**None**: No authentication
```python
PROMETHEUS_AUTH_TYPE=none
```

**Basic Auth**: Username/password
```python
PROMETHEUS_AUTH_TYPE=basic
PROMETHEUS_USERNAME=admin
PROMETHEUS_PASSWORD=secret
```

**Bearer Token**: API token
```python
PROMETHEUS_AUTH_TYPE=bearer
PROMETHEUS_BEARER_TOKEN=your-token-here
```

Implementation:
```python
# backends/prometheus.py
class PrometheusClient:
    def __init__(self, config: PrometheusConfig):
        self.url = config.url
        self.auth = self._setup_auth(config.auth)
    
    def _setup_auth(self, auth_config: BackendAuth):
        if auth_config.type == "basic":
            return httpx.BasicAuth(auth_config.username, auth_config.password)
        elif auth_config.type == "bearer":
            return {"Authorization": f"Bearer {auth_config.bearer_token}"}
        return None
```

### 7.2 MCP Server Authentication (OIDC)

Optional OIDC-based authentication for the MCP server itself.

```python
# auth/oidc.py
from authlib.integrations.httpx_client import AsyncOAuth2Client

class OIDCAuthenticator:
    def __init__(self, config: OIDCConfig):
        if not config.enabled:
            return
        
        self.issuer = config.issuer
        self.client_id = config.client_id
        self.audience = config.audience
        # Setup OIDC validation
    
    async def validate_token(self, token: str) -> bool:
        # Validate JWT token against OIDC provider
        pass
```

When enabled, MCP clients must provide valid OIDC token in requests.

## 8. Time Range Handling

Support multiple time formats for user convenience:

### 8.1 Supported Formats

```python
# Relative time (from now)
"1h"     -> last hour
"30m"    -> last 30 minutes
"24h"    -> last 24 hours
"7d"     -> last 7 days
"1w"     -> last week

# Absolute time
"2025-12-07T10:00:00Z"  -> RFC3339
"1701950400"             -> Unix timestamp

# Special keywords
"now"    -> current time
```

### 8.2 Smart Defaults

```python
# utils/time_helpers.py
class TimeRange:
    @staticmethod
    def parse(start: Optional[str] = None, end: Optional[str] = None):
        """
        Parse time range with smart defaults.
        
        If only start provided:
          - If relative (1h): start = now - 1h, end = now
          - If absolute: end = now
        
        If neither provided:
          - Use DEFAULT_TIME_RANGE from config (default: 1h)
        """
        # Implementation
```

## 9. Error Handling

### 9.1 Error Types

```python
class OtelMCPError(Exception):
    """Base error"""
    pass

class BackendConnectionError(OtelMCPError):
    """Cannot connect to Prometheus/Loki"""
    pass

class QueryError(OtelMCPError):
    """Invalid query or query execution failed"""
    pass

class AuthenticationError(OtelMCPError):
    """Auth failed"""
    pass

class ConfigurationError(OtelMCPError):
    """Invalid configuration"""
    pass
```

### 9.2 Retry Strategy

```python
from tenacity import retry, stop_after_attempt, wait_exponential

@retry(
    stop=stop_after_attempt(3),
    wait=wait_exponential(multiplier=1, min=2, max=10),
    retry=retry_if_exception_type(httpx.NetworkError)
)
async def query_with_retry(self, query: str):
    # Execute query
    pass
```

## 10. Development Phases

### Phase 1: MVP (Week 1-2)
**Goal**: Basic working MCP server with Prometheus

- [x] Project setup, dependencies
- [ ] Configuration from env vars
- [ ] Prometheus client with auth support
- [ ] Basic tools: `query_prometheus`, `query_prometheus_range`
- [ ] Discovery tools: `list_metrics`, `list_labels`
- [ ] MCP server implementation
- [ ] Basic error handling
- [ ] README and setup docs

### Phase 2: Loki Integration (Week 3)
**Goal**: Add Loki support

- [ ] Loki client with auth support
- [ ] Tools: `query_loki`, `search_logs`
- [ ] Discovery: `list_log_labels`
- [ ] Correlation tool: `correlate_metrics_logs`

### Phase 3: High-Level Helpers (Week 4)
**Goal**: Make it easier for AI to use

- [ ] `get_metric_current_value`
- [ ] `get_metric_over_time`
- [ ] `get_log_stats`
- [ ] Smart time range defaults
- [ ] Better error messages

### Phase 4: Security & Production (Week 5-6)
**Goal**: Production-ready

- [ ] OIDC authentication for MCP server
- [ ] Comprehensive testing
- [ ] Rate limiting
- [ ] Query result caching
- [ ] Monitoring/observability of the MCP server itself
- [ ] Docker image
- [ ] Deployment docs

### Phase 5: Advanced Features (Future)
- [ ] MCP Resources implementation
- [ ] Trace support (Tempo/Jaeger)
- [ ] Query result visualization hints
- [ ] Anomaly detection helpers
- [ ] Alert correlation
- [ ] Multi-tenancy support

## 11. Testing Strategy

### 11.1 Unit Tests
```
tests/unit/
├── test_config.py
├── test_time_helpers.py
├── test_prometheus_client.py
├── test_loki_client.py
└── test_tools.py
```

Mock external APIs, test logic in isolation.

### 11.2 Integration Tests
```
tests/integration/
├── test_prometheus_integration.py
├── test_loki_integration.py
└── docker-compose.yml  # Test backends
```

Use Docker to spin up real Prometheus/Loki for testing.

### 11.3 E2E Tests
```
tests/e2e/
└── test_mcp_server.py
```

Test full MCP protocol interaction.

## 12. Example Usage Scenarios

### Scenario 1: High CPU Alert

**Alert fires**: "CPU usage high on api-server"

**AI Agent actions**:
```python
# 1. Get current CPU metric
get_metric_current_value(
    metric="cpu_usage_percent",
    filters={"service": "api-server"}
)

# 2. Get CPU trend
get_metric_over_time(
    metric="cpu_usage_percent",
    filters={"service": "api-server"},
    time_range="1h"
)

# 3. Check for errors in logs
search_logs(
    service="api-server",
    level="error",
    time_range="30m"
)

# 4. Correlate
correlate_metrics_logs(
    service="api-server",
    time_range="1h"
)
```

### Scenario 2: Service Discovery

**Engineer asks**: "What services are being monitored?"

**AI Agent actions**:
```python
# 1. List all services from metrics
list_label_values(label="service")

# 2. List services from logs
list_log_label_values(label="service")

# 3. List available metrics
list_metrics()
```

### Scenario 3: Error Investigation

**Alert**: "Error rate spike in payment-service"

**AI Agent actions**:
```python
# 1. Get error rate metric
query_prometheus_range(
    query='rate(http_requests_total{service="payment-service",status=~"5.."}[5m])',
    start="1h",
    step="1m"
)

# 2. Get error logs
search_logs(
    service="payment-service",
    level="error",
    time_range="30m",
    limit=50
)

# 3. Check related services
get_metric_over_time(
    metric="http_requests_total",
    filters={"status": "500"},
    time_range="1h"
)
```

## 13. Deployment

### 13.1 Docker

```dockerfile
FROM python:3.11-slim

WORKDIR /app

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY src/ ./src/

ENV PYTHONUNBUFFERED=1

CMD ["python", "-m", "src.server"]
```

### 13.2 Environment Setup

```bash
# .env.example
PROMETHEUS_URL=http://prometheus:9090
PROMETHEUS_AUTH_TYPE=none

LOKI_URL=http://loki:3100
LOKI_AUTH_TYPE=none

MCP_AUTH_ENABLED=false
LOG_LEVEL=INFO
```

## 14. Documentation Structure

```
docs/
├── getting-started.md      # Quick start guide
├── configuration.md        # All config options
├── tools-reference.md      # Complete tool documentation
├── authentication.md       # Auth setup guide
├── examples.md            # Usage examples
└── development.md         # Contributing guide
```

## 15. Success Metrics

### 15.1 Technical
- Query response time < 5s for typical queries
- Support 100+ concurrent MCP connections
- Handle Prometheus queries returning 10k+ datapoints
- 99% uptime

### 15.2 Usability
- AI can successfully investigate alerts without human intervention
- Reduces mean time to resolution (MTTR)
- On-call engineers report improved troubleshooting experience

## 16. Open Questions

1. **Rate Limiting**: Should we limit queries per second from AI agents?
2. **Caching**: Cache Prometheus/Loki responses? For how long?
3. **Multi-tenancy**: Support multiple Prometheus/Loki backends?
4. **Query Safety**: Prevent expensive queries that could DDoS backends?
5. **Observability**: How to monitor the MCP server itself?

---

**Version**: 1.0.0  
**Status**: Design Phase  
**Date**: December 7, 2025
