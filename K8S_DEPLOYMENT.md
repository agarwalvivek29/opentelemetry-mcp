# Kubernetes Deployment with Authentik OAuth Proxy

## Architecture

```
Client → Authentik OAuth Proxy → otel-mcp HTTP Server → Prometheus/Loki
         (validates token)         (trusts proxy headers)
```

## Prerequisites

- Kubernetes cluster
- Authentik installed (with outpost for forward auth)
- Nginx Ingress Controller
- Cert-manager (optional, for TLS)

## Step 1: Configure Authentik

### 1.1 Create OAuth2 Provider

In Authentik admin:

1. Go to **Applications** → **Providers** → **Create**
2. Select **Proxy Provider**
3. Configure:
   ```
   Name: otel-mcp-proxy
   Authorization flow: default-provider-authorization-implicit-consent
   Type: Forward auth (single application)
   External host: https://otel-mcp.your-domain.com
   ```
4. Copy the Client ID

### 1.2 Create Application

1. Go to **Applications** → **Applications** → **Create**
2. Configure:
   ```
   Name: otel-mcp
   Slug: otel-mcp
   Provider: otel-mcp-proxy
   ```

### 1.3 Configure Outpost

1. Go to **Outposts** → **Outposts**
2. Select your nginx outpost (or create one)
3. Add the otel-mcp application to the outpost

## Step 2: Build and Push Container

```bash
# Build image
docker build -t your-registry/otel-mcp:latest .

# Push to registry
docker push your-registry/otel-mcp:latest
```

## Step 3: Update Kubernetes Manifests

Edit `k8s/deployment.yaml`:

```yaml
env:
- name: PROMETHEUS_URL
  value: "http://prometheus.monitoring:9090"  # Your Prometheus service
- name: LOKI_URL
  value: "http://loki.monitoring:3100"        # Your Loki service
```

Edit `k8s/authentik-ingress.yaml`:

```yaml
annotations:
  nginx.ingress.kubernetes.io/auth-url: "https://authentik.your-domain.com/outpost.goauthentik.io/auth/nginx"
  nginx.ingress.kubernetes.io/auth-signin: "https://authentik.your-domain.com/outpost.goauthentik.io/start?rd=$escaped_request_uri"

spec:
  tls:
  - hosts:
    - otel-mcp.your-domain.com
  rules:
  - host: otel-mcp.your-domain.com
```

## Step 4: Deploy

```bash
# Deploy application
kubectl apply -f k8s/deployment.yaml

# Create ingress with Authentik auth
kubectl apply -f k8s/authentik-ingress.yaml
```

## Step 5: Verify Deployment

```bash
# Check pods
kubectl get pods -l app=otel-mcp

# Check logs
kubectl logs -l app=otel-mcp

# Test health endpoint (should require auth)
curl https://otel-mcp.your-domain.com/health
# → Redirects to Authentik login

# After logging in, you should see:
# {"status": "healthy", "server": "otel-mcp"}
```

## Using the API

**Authentik handles ALL authentication!** Just use Bearer token:

```bash
# Get token from Authentik (configure token validity in Authentik provider settings)
# Using password grant:
curl -X POST https://authentik.your-domain.com/application/o/token/ \
  -d "grant_type=password" \
  -d "client_id=YOUR_CLIENT_ID" \
  -d "username=YOUR_USERNAME" \
  -d "password=YOUR_PASSWORD" \
  -d "scope=openid email profile"

# Extract access_token from response
TOKEN="eyJhbGci..."

# List tools
curl -H "Authorization: Bearer $TOKEN" \
  https://otel-mcp.your-domain.com/tools

# Call a tool
curl -X POST https://otel-mcp.your-domain.com/call \
  -H "Authorization: Bearer $TOKEN" \
  -H "Content-Type: application/json" \
  -d '{
    "tool": "query_prometheus",
    "arguments": {"query": "up"}
  }'
```

**Browser sessions:** Automatically redirected to Authentik login, then authenticated.

## Claude Desktop Integration

When deployed in K8s, Claude Desktop needs an HTTP client wrapper or use direct API calls.

Option 1: Create a local MCP-to-HTTP bridge
Option 2: Wait for MCP HTTP transport support in Claude Desktop

## Monitoring

### Health Checks

```bash
# Liveness
curl https://otel-mcp.your-domain.com/health

# Check logs
kubectl logs -f -l app=otel-mcp
```

### Metrics

Add Prometheus metrics to the server for monitoring:

```python
# TODO: Add /metrics endpoint
```

## Troubleshooting

### 401 Unauthorized

- Check Authentik outpost is running
- Verify provider configuration
- Check ingress annotations

### 502 Bad Gateway

- Check pods are running: `kubectl get pods -l app=otel-mcp`
- Check logs: `kubectl logs -l app=otel-mcp`
- Verify service: `kubectl get svc otel-mcp`

### Auth Loop (Redirect back to Authentik)

- Check external host in Authentik provider matches ingress host
- Verify outpost has the application assigned
- Check OIDC issuer URL in deployment

### Tools Return Empty Data

- Check Prometheus/Loki URLs in deployment
- Verify network policies allow pod-to-pod communication
- Test backend connectivity from pod:
  ```bash
  kubectl exec -it deployment/otel-mcp -- curl http://prometheus:9090/-/healthy
  ```

## Security Considerations

1. **Server must be behind proxy**: Server trusts X-Forwarded-User headers
2. **No direct access**: Ensure service is ClusterIP only
3. **Ingress only route**: All traffic must go through Authentik ingress
4. **Network policies**: Restrict pod egress to only Prometheus/Loki

### Example Network Policy

```yaml
apiVersion: networking.k8s.io/v1
kind: NetworkPolicy
metadata:
  name: otel-mcp
spec:
  podSelector:
    matchLabels:
      app: otel-mcp
  policyTypes:
  - Egress
  egress:
  # Allow DNS
  - to:
    - namespaceSelector:
        matchLabels:
          name: kube-system
    ports:
    - protocol: UDP
      port: 53
  # Allow Prometheus
  - to:
    - podSelector:
        matchLabels:
          app: prometheus
    ports:
    - protocol: TCP
      port: 9090
  # Allow Loki
  - to:
    - podSelector:
        matchLabels:
          app: loki
    ports:
    - protocol: TCP
      port: 3100
```

## Scaling

```bash
# Scale replicas
kubectl scale deployment otel-mcp --replicas=5

# Or use HPA
kubectl autoscale deployment otel-mcp \
  --cpu-percent=70 \
  --min=2 \
  --max=10
```

## Updating

```bash
# Build new image
docker build -t your-registry/otel-mcp:v1.1.0 .
docker push your-registry/otel-mcp:v1.1.0

# Update deployment
kubectl set image deployment/otel-mcp \
  otel-mcp=your-registry/otel-mcp:v1.1.0

# Or rolling update
kubectl rollout restart deployment/otel-mcp
```
