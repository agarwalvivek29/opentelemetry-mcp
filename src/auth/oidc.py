"""OIDC authentication for MCP server."""

import logging
from typing import Dict, Optional, Any
import httpx
from jose import jwt, JWTError
from datetime import datetime

logger = logging.getLogger(__name__)


class AuthenticationError(Exception):
    """Authentication failed."""
    pass


class OIDCAuthenticator:
    """OIDC token validator for MCP server authentication."""

    def __init__(
        self,
        issuer: str,
        client_id: str,
        audience: Optional[str] = None,
        jwks_uri: Optional[str] = None,
    ):
        """
        Initialize OIDC authenticator.
        
        Args:
            issuer: OIDC issuer URL (e.g., https://authentik.company.com/application/o/otel-mcp/)
            client_id: OAuth2 Client ID
            audience: Expected audience (defaults to client_id if not specified)
            jwks_uri: Optional JWKS URI override (auto-discovered from issuer if not provided)
        """
        # Don't strip trailing slash - issuer must match exactly
        self.issuer = issuer
        self.client_id = client_id
        self.audience = audience or client_id
        self._jwks_uri = jwks_uri
        self._jwks_cache: Optional[Dict[str, Any]] = None
        self._oidc_config: Optional[Dict[str, Any]] = None
        
    async def _get_oidc_config(self) -> Dict[str, Any]:
        """Fetch OIDC configuration from well-known endpoint."""
        if self._oidc_config is not None:
            return self._oidc_config
            
        # Ensure proper URL construction (handle trailing slash)
        issuer_base = self.issuer.rstrip('/')
        well_known_url = f"{issuer_base}/.well-known/openid-configuration"
        logger.info(f"Fetching OIDC config from {well_known_url}")
        
        try:
            async with httpx.AsyncClient() as client:
                response = await client.get(well_known_url, timeout=10.0)
                response.raise_for_status()
                self._oidc_config = response.json()
                logger.info(f"OIDC config loaded: issuer={self._oidc_config.get('issuer')}")
                return self._oidc_config
        except Exception as e:
            logger.error(f"Failed to fetch OIDC config: {e}")
            raise AuthenticationError(f"Failed to fetch OIDC configuration: {e}")
    
    async def _get_jwks(self) -> Dict[str, Any]:
        """Fetch JSON Web Key Set for token validation."""
        if self._jwks_cache is not None:
            return self._jwks_cache
            
        # Use explicit JWKS URI or discover from OIDC config
        if self._jwks_uri:
            jwks_uri = self._jwks_uri
        else:
            config = await self._get_oidc_config()
            jwks_uri = config.get("jwks_uri")
            if not jwks_uri:
                raise AuthenticationError("No jwks_uri found in OIDC configuration")
        
        logger.info(f"Fetching JWKS from {jwks_uri}")
        
        try:
            async with httpx.AsyncClient() as client:
                response = await client.get(jwks_uri, timeout=10.0)
                response.raise_for_status()
                self._jwks_cache = response.json()
                logger.debug(f"JWKS loaded with {len(self._jwks_cache.get('keys', []))} keys")
                return self._jwks_cache
        except Exception as e:
            logger.error(f"Failed to fetch JWKS: {e}")
            raise AuthenticationError(f"Failed to fetch JWKS: {e}")
    
    def _get_signing_key(self, token: str, jwks: Dict[str, Any]) -> Dict[str, Any]:
        """Extract signing key from JWKS based on token header."""
        try:
            # Decode header without verification to get key ID
            unverified_header = jwt.get_unverified_header(token)
            kid = unverified_header.get("kid")
            
            if not kid:
                raise AuthenticationError("Token missing 'kid' in header")
            
            # Find matching key in JWKS
            for key in jwks.get("keys", []):
                if key.get("kid") == kid:
                    return key
            
            raise AuthenticationError(f"Unable to find signing key with kid={kid}")
            
        except JWTError as e:
            raise AuthenticationError(f"Invalid token format: {e}")
    
    async def validate_token(self, token: str) -> Dict[str, Any]:
        """
        Validate JWT token and return claims.
        
        Args:
            token: JWT access token or ID token
            
        Returns:
            Token claims dictionary
            
        Raises:
            AuthenticationError: If token is invalid
        """
        try:
            # Get OIDC config and JWKS for signature verification
            oidc_config = await self._get_oidc_config()
            jwks = await self._get_jwks()
            signing_key = self._get_signing_key(token, jwks)
            
            # Use the issuer from OIDC config (authoritative source)
            issuer_from_config = oidc_config.get("issuer", self.issuer)
            
            # Verify and decode token
            claims = jwt.decode(
                token,
                signing_key,
                algorithms=["RS256", "ES256"],
                audience=self.audience,
                issuer=issuer_from_config,
                options={
                    "verify_signature": True,
                    "verify_exp": True,
                    "verify_nbf": True,
                    "verify_iat": True,
                    "verify_aud": True,
                    "verify_iss": True,
                }
            )
            
            # Additional validation
            now = datetime.utcnow().timestamp()
            
            # Check expiration
            exp = claims.get("exp")
            if exp and now > exp:
                raise AuthenticationError("Token has expired")
            
            # Check not-before
            nbf = claims.get("nbf")
            if nbf and now < nbf:
                raise AuthenticationError("Token not yet valid")
            
            # Validate client_id claim
            azp = claims.get("azp") or claims.get("client_id")
            if azp != self.client_id:
                logger.warning(f"Token client_id mismatch: expected={self.client_id}, got={azp}")
            
            logger.info(f"Token validated successfully for subject: {claims.get('sub')}")
            return claims
            
        except JWTError as e:
            logger.error(f"JWT validation failed: {e}")
            raise AuthenticationError(f"Invalid token: {e}")
        except Exception as e:
            logger.error(f"Token validation error: {e}")
            raise AuthenticationError(f"Token validation failed: {e}")
    
    async def authenticate_request(self, authorization: Optional[str]) -> Dict[str, Any]:
        """
        Authenticate request from Authorization header.
        
        Args:
            authorization: Authorization header value (e.g., "Bearer <token>")
            
        Returns:
            Token claims dictionary
            
        Raises:
            AuthenticationError: If authentication fails
        """
        if not authorization:
            raise AuthenticationError("Missing Authorization header")
        
        # Parse Bearer token
        parts = authorization.split()
        if len(parts) != 2 or parts[0].lower() != "bearer":
            raise AuthenticationError("Invalid Authorization header format. Expected: Bearer <token>")
        
        token = parts[1]
        return await self.validate_token(token)
    
    def refresh_cache(self):
        """Clear cached OIDC config and JWKS to force refresh."""
        self._oidc_config = None
        self._jwks_cache = None
        logger.info("OIDC cache cleared")
