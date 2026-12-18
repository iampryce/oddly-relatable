"""OAuth for the MCP server: claude.ai registers itself, the owner signs in once with the owner password, and Claude
holds a short-lived token. Codes and tokens are stored only as hashes. The dashboard's open mode (AUTH_DISABLED) has no
effect here: the MCP server always requires this sign-in."""
from __future__ import annotations

import hashlib
import html
import secrets
import time
from urllib.parse import urlsplit

from mcp.server.auth.provider import (AccessToken, AuthorizationCode, AuthorizationParams, AuthorizeError, RefreshToken,
                                      RegistrationError, TokenError, construct_redirect_uri)
from mcp.shared.auth import OAuthClientInformationFull, OAuthToken
from starlette.requests import Request
from starlette.responses import HTMLResponse, RedirectResponse, Response

from . import auth
from .config import get_settings
from .db import session_scope
from .models import OAuthRecord

SCOPE = "studio"
ACCESS_SECONDS, REFRESH_SECONDS, CODE_SECONDS, PENDING_SECONDS = 3600, 60 * 86400, 120, 600
MAX_CLIENTS = 200


def resource_url() -> str:
    return get_settings().mcp_public_url + "/mcp"


def _hash(value: str) -> str:
    return hashlib.sha256(value.encode()).hexdigest()


def _put(kind: str, key: str, data: dict, ttl: int | None = None) -> None:
    with session_scope() as db:
        db.query(OAuthRecord).filter(OAuthRecord.expires_at < int(time.time())).delete()
        db.merge(OAuthRecord(kind=kind, key=key, data=data, expires_at=int(time.time()) + ttl if ttl else None))


def _get(kind: str, key: str) -> tuple[dict, int | None] | None:
    with session_scope() as db:
        r = db.get(OAuthRecord, (kind, key))
        if r is None or (r.expires_at and r.expires_at < time.time()):
            return None
        return dict(r.data), r.expires_at


def _take(kind: str, key: str) -> dict | None:
    """Read and delete in one step, so a code or refresh token works once."""
    found = _get(kind, key)
    if found is None:
        return None
    with session_scope() as db:
        if not db.query(OAuthRecord).filter_by(kind=kind, key=key).delete():
            return None
    return found[0]


def _make_room() -> None:
    """Anyone can register, so a full list drops the oldest client that holds no sign-in instead of refusing."""
    with session_scope() as db:
        clients = db.query(OAuthRecord).filter_by(kind="client").all()
        if len(clients) < MAX_CLIENTS:
            return
        in_use = {r.data.get("client_id") for r in db.query(OAuthRecord).filter(
            OAuthRecord.kind != "client", OAuthRecord.expires_at >= int(time.time()))}
        idle = sorted((c for c in clients if c.key not in in_use), key=lambda c: c.data.get("client_id_issued_at") or 0)
        if not idle:
            raise RegistrationError("invalid_client_metadata", "too many registered clients")
        for c in idle[:len(clients) - MAX_CLIENTS + 1]:
            db.delete(c)


def _safe_redirect(uri: str) -> bool:
    parts = urlsplit(uri)
    return parts.scheme == "https" or (parts.scheme == "http" and parts.hostname in ("localhost", "127.0.0.1"))


class Provider:
    async def get_client(self, client_id: str) -> OAuthClientInformationFull | None:
        found = _get("client", client_id)
        return OAuthClientInformationFull.model_validate(found[0]) if found else None

    async def register_client(self, client_info: OAuthClientInformationFull) -> None:
        if not all(_safe_redirect(str(u)) for u in client_info.redirect_uris or []):
            raise RegistrationError("invalid_redirect_uri", "redirect addresses must use https (or localhost)")
        _make_room()
        _put("client", client_info.client_id, client_info.model_dump(mode="json"))

    async def authorize(self, client: OAuthClientInformationFull, params: AuthorizationParams) -> str:
        if params.resource and params.resource.rstrip("/") != resource_url():
            raise AuthorizeError("invalid_request", "this server only issues access to its own MCP endpoint")
        request_id = secrets.token_urlsafe(32)
        _put("pending", _hash(request_id), {"client_id": client.client_id, "client_name": client.client_name or "",
                                            "params": params.model_dump(mode="json")}, PENDING_SECONDS)
        return f"{get_settings().mcp_public_url}/oauth/consent?request={request_id}"

    async def load_authorization_code(self, client, authorization_code: str) -> AuthorizationCode | None:
        found = _get("code", _hash(authorization_code))
        if found is None or found[0]["client_id"] != client.client_id:
            return None
        return AuthorizationCode(code=authorization_code, **found[0])

    async def exchange_authorization_code(self, client, authorization_code: AuthorizationCode) -> OAuthToken:
        if _take("code", _hash(authorization_code.code)) is None:
            raise TokenError("invalid_grant", "that code was already used")
        return self._issue(client.client_id, authorization_code.scopes, authorization_code.subject or "")

    def _issue(self, client_id: str, scopes: list[str], subject: str) -> OAuthToken:
        access, refresh = secrets.token_urlsafe(32), secrets.token_urlsafe(32)
        data = {"client_id": client_id, "scopes": scopes, "subject": subject, "resource": resource_url()}
        _put("access", _hash(access), {**data, "refresh": _hash(refresh)}, ACCESS_SECONDS)
        _put("refresh", _hash(refresh), {**data, "access": _hash(access)}, REFRESH_SECONDS)
        return OAuthToken(access_token=access, token_type="Bearer", expires_in=ACCESS_SECONDS, scope=" ".join(scopes),
                          refresh_token=refresh)

    async def load_refresh_token(self, client, refresh_token: str) -> RefreshToken | None:
        found = _get("refresh", _hash(refresh_token))
        if found is None or found[0]["client_id"] != client.client_id:
            return None
        d, expires = found
        return RefreshToken(token=refresh_token, client_id=d["client_id"], scopes=d["scopes"], expires_at=expires,
                            resource=d["resource"], subject=d["subject"])

    async def exchange_refresh_token(self, client, refresh_token: RefreshToken, scopes: list[str]) -> OAuthToken:
        old = _take("refresh", _hash(refresh_token.token))
        if old is None:
            raise TokenError("invalid_grant", "that refresh token was already used")
        _take("access", old["access"])
        return self._issue(client.client_id, scopes or old["scopes"], old["subject"])

    async def load_access_token(self, token: str) -> AccessToken | None:
        found = _get("access", _hash(token))
        if found is None:
            return None
        d, expires = found
        return AccessToken(token=token, client_id=d["client_id"], scopes=d["scopes"], expires_at=expires,
                           resource=d["resource"], subject=d["subject"])

    async def revoke_token(self, token) -> None:
        for kind, other, pair in (("access", "refresh", "refresh"), ("refresh", "access", "access")):
            d = _take(kind, _hash(token.token))
            if d:
                _take(other, d[pair])

    async def exchange_identity_assertion(self, client, params):
        raise TokenError("unsupported_grant_type", "not supported")


PAGE = """<!doctype html><meta charset=utf-8><meta name=viewport content="width=device-width,initial-scale=1">
<title>Connect Claude | Barnaby Blinks Studio</title>
<style>body{{background:#f7f9fc;color:#111827;font:16px/1.5 system-ui;display:grid;place-items:center;min-height:100vh;margin:0}}
main{{width:min(92vw,380px);background:#fff;border:1px solid #dfe5ee;border-radius:16px;padding:28px}}
input,button{{width:100%;box-sizing:border-box;margin-top:10px;padding:11px;border-radius:10px;border:1px solid #dfe5ee;background:#fff;color:inherit;font:inherit}}
button{{background:#2563eb;color:#fff;border:0;font-weight:600}}.e{{color:#b91c1c}}small{{color:#5b6474}}</style>
<main><h2>Connect to the studio</h2><p><b>{client}</b> is asking to run your studio: search footage, write scripts,
render and (after you approve a video) publish.</p><small>You will be returned to {host}. Only continue if you just
started this connection yourself.</small>{error}
<form method=post><input name=email placeholder="Username" required autocomplete=username autocapitalize=none spellcheck=false>
<input name=password type=password placeholder="Owner password" required autocomplete=current-password>
<button>Allow access</button></form></main>"""

HEADERS = {"Cache-Control": "no-store", "X-Frame-Options": "DENY", "Referrer-Policy": "no-referrer",
           "Content-Security-Policy": "default-src 'none'; style-src 'unsafe-inline'; frame-ancestors 'none'"}


async def consent(request: Request) -> Response:
    request_id = request.query_params.get("request", "")
    found = _get("pending", _hash(request_id))
    if found is None:
        return HTMLResponse("This sign-in link has expired. Start the connection again in Claude.", 400, headers=HEADERS)
    pending = found[0]
    params = pending["params"]
    error = ""
    if request.method == "POST":
        form = await request.form()
        s = get_settings()
        client = request.headers.get("x-forwarded-for", "").split(",")[-1].strip() or (request.client.host if request.client else "?")
        try:
            auth.check_rate(client)
        except Exception:
            return HTMLResponse("Too many failed sign-in attempts. Wait 15 minutes.", 429, headers=HEADERS)
        if not s.owner_password_hash or not s.owner_email:
            error = "The studio has no owner password configured (OWNER_EMAIL, OWNER_PASSWORD_HASH)."
        elif (str(form.get("email", "")).strip().lower() == s.owner_email.lower()
              and auth.verify_password(str(form.get("password", "")), s.owner_password_hash)):
            if _take("pending", _hash(request_id)) is None:
                return HTMLResponse("This sign-in was already used.", 400, headers=HEADERS)
            code = secrets.token_urlsafe(32)
            _put("code", _hash(code), {
                "client_id": pending["client_id"], "scopes": params.get("scopes") or [SCOPE],
                "expires_at": time.time() + CODE_SECONDS, "code_challenge": params["code_challenge"],
                "redirect_uri": params["redirect_uri"],
                "redirect_uri_provided_explicitly": params["redirect_uri_provided_explicitly"],
                "resource": resource_url(), "subject": s.owner_email}, CODE_SECONDS)
            return RedirectResponse(construct_redirect_uri(params["redirect_uri"], code=code, state=params.get("state"),
                                                           iss=s.mcp_public_url), 302, headers=HEADERS)
        else:
            auth.record_failure(client)
            error = "That email and password did not match."
    page = PAGE.format(client=html.escape(pending["client_name"] or "An application"),
                       host=html.escape(urlsplit(params["redirect_uri"]).netloc),
                       error=f"<p class=e>{html.escape(error)}</p>" if error else "")
    # The browser must be allowed to follow the redirect back to the client after the form is sent.
    return HTMLResponse(page, 401 if error else 200, headers=HEADERS)
