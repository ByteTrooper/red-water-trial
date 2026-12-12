"""Verify the private pilot's Access application identity at the origin."""
from __future__ import annotations

import os
import re
from dataclasses import dataclass


@dataclass(frozen=True)
class Reviewer:
    subject: str
    expires: int


class Access:
    def __init__(self, team: str, audience: str, emails: str, origin: str):
        import jwt

        self.invited = frozenset(v.strip().casefold() for v in emails.split(",") if v.strip())
        if (not re.fullmatch(r"[a-z0-9][a-z0-9-]{0,62}", team)
                or not audience.strip() or not self.invited
                or not all(re.fullmatch(r"[^@\s*]+@[^@\s*]+\.[^@\s*]+", v) for v in self.invited)
                or not re.fullmatch(r"https://[a-z0-9-]+(?:\.[a-z0-9-]+)+", origin)):
            raise ValueError("Set the Access team, audience, exact reviewer emails and HTTPS origin.")
        self.issuer = f"https://{team}.cloudflareaccess.com"
        self.audience = audience
        self.origin = origin
        self.jwks = jwt.PyJWKClient(f"{self.issuer}/cdn-cgi/access/certs", timeout=4)

    @classmethod
    def from_env(cls):
        return cls(*(os.environ.get("REDWATER_" + name, "").strip()
                     for name in ("ACCESS_TEAM", "ACCESS_AUD", "INVITED_EMAILS", "REVIEW_ORIGIN")))

    def verify(self, assertion: str) -> Reviewer | None:
        import jwt

        if not assertion or len(assertion) > 16384:
            return None
        try:
            header = jwt.get_unverified_header(assertion)
            if header.get("alg") != "RS256" or not isinstance(header.get("kid"), str):
                return None
            signing = self.jwks.get_signing_key(header["kid"])
            claims = jwt.decode(
                assertion, signing.key, algorithms=["RS256"], issuer=self.issuer,
                audience=self.audience, options={"require": [
                    "exp", "iat", "sub", "iss", "aud", "email", "type",
                ]},
            )
            if claims["type"] != "app" or claims["email"].casefold() not in self.invited:
                return None
            if not isinstance(claims["sub"], str) or not claims["sub"]:
                return None
            return Reviewer(claims["sub"], int(claims["exp"]))
        except (jwt.PyJWTError, ValueError, TypeError, AttributeError, OSError, OverflowError):
            return None
