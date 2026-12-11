"""Principal dependency (T036). owner_id comes only from the verified credential."""

from dataclasses import dataclass
from typing import Literal

from fastapi import Request

from app.api.errors import ApiError
from app.auth import api_tokens, sessions
from app.db import access

UNAUTHENTICATED = ("unauthenticated", "Sign in again or use a valid personal access token.")


@dataclass(frozen=True)
class Principal:
    owner_id: str
    kind: Literal["session", "pat"]
    session_id: str | None = None


def _unauthenticated() -> ApiError:
    return ApiError(
        401, UNAUTHENTICATED[0], UNAUTHENTICATED[1], headers={"WWW-Authenticate": "Bearer"}
    )


def principal_from_request(request: Request) -> Principal:
    """Read only the Authorization header. Body, query, and other headers never supply owner_id."""
    header = request.headers.get("authorization", "")
    scheme, _, credential = header.partition(" ")
    if scheme != "Bearer" or not credential.strip():
        raise _unauthenticated()
    credential = credential.strip()
    if credential.startswith(api_tokens.TOKEN_PREFIX):
        try:
            return Principal(owner_id=api_tokens.resolve_token(credential), kind="pat")
        except api_tokens.TokenInvalid as exc:
            raise _unauthenticated() from exc
    try:
        owner_id, session_id = sessions.verify_session_claims(credential)
    except sessions.SessionInvalid as exc:
        raise _unauthenticated() from exc
    if access.session_revoked(owner_id, session_id):
        raise _unauthenticated()
    return Principal(owner_id=owner_id, kind="session", session_id=session_id)


def get_principal(request: Request) -> Principal:
    return principal_from_request(request)


def get_session_principal(request: Request) -> Principal:
    """Token management accepts a web session only; a PAT cannot mint or list other PATs (contract)."""
    principal = principal_from_request(request)
    if principal.kind != "session":
        raise _unauthenticated()
    return principal
