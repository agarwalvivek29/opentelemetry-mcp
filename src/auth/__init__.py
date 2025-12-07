"""Authentication module for OIDC support."""

from .oidc import OIDCAuthenticator, AuthenticationError

__all__ = ["OIDCAuthenticator", "AuthenticationError"]
