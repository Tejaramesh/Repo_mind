"""Sign-in routes and /me (T039). The three sign-in routes need no credential."""

from datetime import UTC, datetime, timedelta

from fastapi import APIRouter, Depends, Response
from fastapi.responses import RedirectResponse
from pydantic import BaseModel

from app.api.deps import Principal, get_principal, get_session_principal
from app.api.errors import ApiError
from app.auth import codes, github_oauth, sessions
from app.config import SESSION_TTL_SECONDS, get_settings
from app.db import access
from app.services import token_service

router = APIRouter()


class ExchangeBody(BaseModel):
    code: str = ""


@router.get("/auth/github/login")
def github_login() -> RedirectResponse:
    return RedirectResponse(github_oauth.login_redirect_url(), status_code=302)


@router.get("/auth/github/callback")
def github_callback(code: str = "", state: str = "") -> RedirectResponse:
    frontend = get_settings().frontend_origin.rstrip("/")
    try:
        url = github_oauth.handle_callback(code, state)
    except github_oauth.SignInFailed:
        return RedirectResponse(f"{frontend}/?error=signin_failed", status_code=302)
    return RedirectResponse(url, status_code=302)


@router.get("/auth/mcp/login")
def mcp_login(callback: str = "", state: str = "") -> RedirectResponse:
    """Start GitHub sign-in for the local MCP adapter. The adapter receives a login code on its
    loopback callback and exchanges it for a personal access token (see /auth/mcp/exchange)."""
    try:
        url = github_oauth.mcp_login_redirect_url(callback, state)
    except github_oauth.InvalidCallback as exc:
        raise ApiError(400, "invalid_callback", "The sign-in callback is not allowed.") from exc
    return RedirectResponse(url, status_code=302)


@router.post("/auth/mcp/exchange")
def mcp_exchange(body: ExchangeBody) -> dict:
    """Trade a single-use MCP login code for a new personal access token. The token is returned once."""
    try:
        owner_id = codes.exchange_login_code(body.code)
    except codes.InvalidCode as exc:
        raise ApiError(400, "invalid_code", "The sign-in code is invalid or has expired.") from exc
    created = token_service.create_token_for_owner(owner_id, "Claude Code (MCP)")
    return {"token": created["token"], "owner_login": access.get_user_login(owner_id) or ""}


@router.post("/auth/exchange")
def exchange(body: ExchangeBody) -> dict:
    try:
        owner_id = codes.exchange_login_code(body.code)
    except codes.InvalidCode as exc:
        raise ApiError(400, "invalid_code", "The sign-in code is invalid or has expired.") from exc
    token = sessions.issue_session(owner_id)
    expires_at = datetime.now(UTC) + timedelta(seconds=SESSION_TTL_SECONDS)
    return {
        "session_token": token,
        "expires_at": expires_at.isoformat(),
        "owner_login": access.get_user_login(owner_id) or "",
    }


@router.post("/auth/logout", status_code=204)
def logout(principal: Principal = Depends(get_session_principal)) -> Response:
    """Revoke this web session. Other sessions and personal access tokens are not affected."""
    if principal.session_id:
        access.revoke_session(principal.owner_id, principal.session_id)
    return Response(status_code=204)


@router.get("/me")
def me(principal: Principal = Depends(get_principal)) -> dict:
    if principal.kind != "session":
        raise ApiError(401, "unauthenticated", "Sign in with GitHub to view your profile.")
    return {"owner_login": access.get_user_login(principal.owner_id) or ""}
