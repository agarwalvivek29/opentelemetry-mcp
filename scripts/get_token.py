#!/usr/bin/env python3
"""Helper script to get OAuth2 tokens from Authentik or other OIDC providers."""

import argparse
import sys
import json
import httpx
from urllib.parse import urljoin


def get_token_endpoint(issuer: str) -> str:
    """
    Discover token endpoint from OIDC well-known configuration.
    
    Args:
        issuer: OIDC issuer URL
        
    Returns:
        Token endpoint URL
    """
    well_known_url = urljoin(issuer, '.well-known/openid-configuration')
    
    try:
        response = httpx.get(well_known_url, timeout=10.0)
        response.raise_for_status()
        config = response.json()
        token_endpoint = config.get('token_endpoint')
        
        if not token_endpoint:
            print(f"❌ No token_endpoint found in OIDC configuration", file=sys.stderr)
            sys.exit(1)
            
        return token_endpoint
        
    except Exception as e:
        print(f"❌ Failed to fetch OIDC configuration from {well_known_url}", file=sys.stderr)
        print(f"   Error: {e}", file=sys.stderr)
        sys.exit(1)


def get_token_client_credentials(
    token_endpoint: str,
    client_id: str,
    client_secret: str,
    scope: str = "openid email profile"
) -> dict:
    """
    Get token using client credentials grant.
    
    Args:
        token_endpoint: OAuth2 token endpoint URL
        client_id: OAuth2 client ID
        client_secret: OAuth2 client secret
        scope: Requested scopes
        
    Returns:
        Token response dictionary
    """
    data = {
        "grant_type": "client_credentials",
        "client_id": client_id,
        "client_secret": client_secret,
        "scope": scope,
    }
    
    try:
        response = httpx.post(
            token_endpoint,
            data=data,
            headers={"Content-Type": "application/x-www-form-urlencoded"},
            timeout=10.0
        )
        response.raise_for_status()
        return response.json()
        
    except httpx.HTTPStatusError as e:
        print(f"❌ Token request failed with status {e.response.status_code}", file=sys.stderr)
        print(f"   Response: {e.response.text}", file=sys.stderr)
        sys.exit(1)
    except Exception as e:
        print(f"❌ Token request failed: {e}", file=sys.stderr)
        sys.exit(1)


def get_token_password(
    token_endpoint: str,
    client_id: str,
    username: str,
    password: str,
    scope: str = "openid email profile"
) -> dict:
    """
    Get token using resource owner password credentials grant.
    
    Args:
        token_endpoint: OAuth2 token endpoint URL
        client_id: OAuth2 client ID
        username: User username
        password: User password
        scope: Requested scopes
        
    Returns:
        Token response dictionary
    """
    data = {
        "grant_type": "password",
        "client_id": client_id,
        "username": username,
        "password": password,
        "scope": scope,
    }
    
    try:
        response = httpx.post(
            token_endpoint,
            data=data,
            headers={"Content-Type": "application/x-www-form-urlencoded"},
            timeout=10.0
        )
        response.raise_for_status()
        return response.json()
        
    except httpx.HTTPStatusError as e:
        print(f"❌ Token request failed with status {e.response.status_code}", file=sys.stderr)
        print(f"   Response: {e.response.text}", file=sys.stderr)
        sys.exit(1)
    except Exception as e:
        print(f"❌ Token request failed: {e}", file=sys.stderr)
        sys.exit(1)


def decode_token_info(token: str) -> dict:
    """
    Decode JWT token without verification to show claims.
    
    Args:
        token: JWT token string
        
    Returns:
        Token claims dictionary
    """
    try:
        from jose import jwt
        return jwt.get_unverified_claims(token)
    except Exception:
        return {}


def main():
    parser = argparse.ArgumentParser(
        description="Get OAuth2/OIDC access token from Authentik or other providers",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
Examples:
  # Client credentials (service account)
  %(prog)s \\
    --issuer https://authentik.company.com/application/o/otel-mcp/ \\
    --client-id otel-mcp \\
    --client-secret supersecret \\
    --grant-type client_credentials

  # Password grant (user login)
  %(prog)s \\
    --issuer https://authentik.company.com/application/o/otel-mcp/ \\
    --client-id otel-mcp \\
    --username john.doe \\
    --password mypassword \\
    --grant-type password

  # From environment variables
  export OIDC_ISSUER="https://authentik.company.com/application/o/otel-mcp/"
  export OIDC_CLIENT_ID="otel-mcp"
  export OIDC_CLIENT_SECRET="supersecret"
  %(prog)s --grant-type client_credentials
        """
    )
    
    parser.add_argument(
        '--issuer',
        help='OIDC issuer URL (e.g., https://authentik.company.com/application/o/otel-mcp/)',
        default=None
    )
    parser.add_argument(
        '--token-endpoint',
        help='OAuth2 token endpoint URL (auto-discovered if not provided)',
        default=None
    )
    parser.add_argument(
        '--client-id',
        help='OAuth2 client ID',
        default=None
    )
    parser.add_argument(
        '--client-secret',
        help='OAuth2 client secret (for client_credentials grant)',
        default=None
    )
    parser.add_argument(
        '--username',
        help='Username (for password grant)',
        default=None
    )
    parser.add_argument(
        '--password',
        help='Password (for password grant)',
        default=None
    )
    parser.add_argument(
        '--grant-type',
        choices=['client_credentials', 'password'],
        default='client_credentials',
        help='OAuth2 grant type to use (default: client_credentials)'
    )
    parser.add_argument(
        '--scope',
        default='openid email profile',
        help='OAuth2 scopes to request (default: "openid email profile")'
    )
    parser.add_argument(
        '--output',
        choices=['token', 'json', 'export'],
        default='token',
        help='Output format: token (just the token), json (full response), export (shell export command)'
    )
    parser.add_argument(
        '--decode',
        action='store_true',
        help='Decode and display token claims (no verification)'
    )
    
    args = parser.parse_args()
    
    # Load from environment variables if not provided
    import os
    issuer = args.issuer or os.getenv('OIDC_ISSUER') or os.getenv('MCP_OIDC_ISSUER')
    client_id = args.client_id or os.getenv('OIDC_CLIENT_ID') or os.getenv('MCP_OIDC_CLIENT_ID')
    client_secret = args.client_secret or os.getenv('OIDC_CLIENT_SECRET')
    username = args.username or os.getenv('OIDC_USERNAME')
    password = args.password or os.getenv('OIDC_PASSWORD')
    
    # Validate required parameters
    if not client_id:
        print("❌ --client-id is required (or set OIDC_CLIENT_ID env var)", file=sys.stderr)
        sys.exit(1)
    
    # Discover or use token endpoint
    if args.token_endpoint:
        token_endpoint = args.token_endpoint
    else:
        if not issuer:
            print("❌ --issuer is required when --token-endpoint is not provided", file=sys.stderr)
            print("   (or set OIDC_ISSUER env var)", file=sys.stderr)
            sys.exit(1)
        
        print(f"🔍 Discovering token endpoint from {issuer}", file=sys.stderr)
        token_endpoint = get_token_endpoint(issuer)
        print(f"✅ Token endpoint: {token_endpoint}", file=sys.stderr)
        print(file=sys.stderr)
    
    # Get token based on grant type
    print(f"🔐 Requesting token using {args.grant_type} grant...", file=sys.stderr)
    
    if args.grant_type == 'client_credentials':
        if not client_secret:
            print("❌ --client-secret is required for client_credentials grant", file=sys.stderr)
            print("   (or set OIDC_CLIENT_SECRET env var)", file=sys.stderr)
            sys.exit(1)
        
        token_response = get_token_client_credentials(
            token_endpoint,
            client_id,
            client_secret,
            args.scope
        )
    
    elif args.grant_type == 'password':
        if not username or not password:
            print("❌ --username and --password are required for password grant", file=sys.stderr)
            print("   (or set OIDC_USERNAME and OIDC_PASSWORD env vars)", file=sys.stderr)
            sys.exit(1)
        
        token_response = get_token_password(
            token_endpoint,
            client_id,
            username,
            password,
            args.scope
        )
    
    print("✅ Token obtained successfully!", file=sys.stderr)
    print(file=sys.stderr)
    
    # Output based on format
    access_token = token_response.get('access_token')
    
    if args.output == 'token':
        print(access_token)
    
    elif args.output == 'json':
        print(json.dumps(token_response, indent=2))
    
    elif args.output == 'export':
        print(f"export OIDC_TOKEN='{access_token}'")
        print(f"# Token type: {token_response.get('token_type', 'Bearer')}")
        print(f"# Expires in: {token_response.get('expires_in', 'unknown')} seconds")
    
    # Decode token if requested
    if args.decode:
        print(file=sys.stderr)
        print("📋 Token Claims:", file=sys.stderr)
        claims = decode_token_info(access_token)
        if claims:
            print(json.dumps(claims, indent=2), file=sys.stderr)
        else:
            print("   (Unable to decode - python-jose may not be installed)", file=sys.stderr)
    
    # Show usage hint
    if args.output == 'token':
        print(file=sys.stderr)
        print("💡 To use this token:", file=sys.stderr)
        print(f"   export OIDC_TOKEN='{access_token}'", file=sys.stderr)
        print("   uv run python test_oidc_auth.py", file=sys.stderr)


if __name__ == '__main__':
    main()
