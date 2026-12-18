#!/usr/bin/env python3
"""Check a deployed connector the way claude.ai uses it: discovery, registration, sign-in with PKCE, tools, refresh.

    python3 check-connector.py https://studio-staging.example.com

Asks for the owner email and password (or reads OWNER_EMAIL and OWNER_PASSWORD). Nothing secret is printed or saved,
and the token it obtains is revoked at the end. --insecure accepts a local test certificate. Standard library only."""
import base64
import getpass
import hashlib
import json
import os
import secrets
import ssl
import sys
import urllib.error
import urllib.request
from urllib.parse import parse_qs, urlencode, urlsplit

CALLBACK = "https://claude.ai/api/mcp/auth_callback"


class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *args):
        return None


def main() -> int:
    args = [a for a in sys.argv[1:] if a != "--insecure"]
    if len(args) != 1:
        print(__doc__)
        return 2
    base = args[0].rstrip("/").removesuffix("/mcp")
    url = base + "/mcp"
    context = ssl._create_unverified_context() if "--insecure" in sys.argv else ssl.create_default_context()
    opener = urllib.request.build_opener(NoRedirect, urllib.request.HTTPSHandler(context=context))

    def send(target, *, form=None, body=None, headers=None):
        data, headers = None, dict(headers or {})
        if form is not None:
            data, headers["Content-Type"] = urlencode(form).encode(), "application/x-www-form-urlencoded"
        elif body is not None:
            data, headers["Content-Type"] = json.dumps(body).encode(), "application/json"
        try:
            r = opener.open(urllib.request.Request(target, data=data, headers=headers), timeout=10)
        except urllib.error.HTTPError as e:
            r = e
        return r.status, r.headers, r.read().decode()

    def check(ok, what):
        print(("ok    " if ok else "FAIL  ") + what)
        if not ok:
            raise SystemExit(1)

    parts = urlsplit(url)
    check(parts.scheme == "https" and parts.port in (None, 443), "address is https on port 443 (claude.ai needs both)")
    status, headers, _ = send(url, body={})
    check(status == 401 and "resource_metadata=" in headers.get("WWW-Authenticate", ""), "anonymous call gets 401 and says where to sign in")
    meta = json.loads(send(headers["WWW-Authenticate"].split('resource_metadata="')[1].split('"')[0])[2])
    check(meta["resource"] == url, "protected resource is exactly the connector address")
    issuer = meta["authorization_servers"][0]
    server = json.loads(send(issuer.rstrip("/") + "/.well-known/oauth-authorization-server")[2])
    check(server["issuer"] == issuer, "authorization server metadata matches its issuer")
    check("S256" in server.get("code_challenge_methods_supported", []), "PKCE S256 is advertised")
    check("registration_endpoint" in server, "dynamic client registration is offered")

    email = os.environ.get("OWNER_EMAIL") or input("Owner email: ")
    password = os.environ.get("OWNER_PASSWORD") or getpass.getpass("Owner password: ")

    def connect(method):
        """Register, sign in and get a token, as a public client or one holding a secret (claude.ai may do either)."""
        status, _, text = send(server["registration_endpoint"], body={
            "client_name": "Connector check", "redirect_uris": [CALLBACK], "token_endpoint_auth_method": method,
            "grant_types": ["authorization_code", "refresh_token"], "response_types": ["code"], "scope": "studio"})
        check(status == 201, f"claude.ai's callback address can register (client authentication: {method})")
        client = json.loads(text)
        who = {"client_id": client["client_id"], "client_secret": client.get("client_secret") or ""}
        verifier = secrets.token_urlsafe(48)
        challenge = base64.urlsafe_b64encode(hashlib.sha256(verifier.encode()).digest()).decode().rstrip("=")
        status, headers, _ = send(server["authorization_endpoint"] + "?" + urlencode({
            "response_type": "code", "client_id": who["client_id"], "redirect_uri": CALLBACK, "code_challenge": challenge,
            "code_challenge_method": "S256", "state": "check", "scope": "studio", "resource": url}))
        check(status == 302, "authorization leads to the sign-in page")
        consent = headers["Location"]
        check(send(consent)[0] == 200, "sign-in page loads")
        status, headers, _ = send(consent, form={"email": email, "password": password})
        check(status == 302 and headers.get("Location", "").startswith(CALLBACK), "owner sign-in returns to claude.ai")
        back = parse_qs(urlsplit(headers["Location"]).query)
        check("iss" not in back or back["iss"][0] == issuer, "returned issuer matches the metadata")
        status, _, text = send(server["token_endpoint"], form={
            "grant_type": "authorization_code", "code": back["code"][0], "redirect_uri": CALLBACK,
            "code_verifier": verifier, "resource": url, **who})
        check(status == 200, "code is exchanged for a token")
        return who, json.loads(text)

    def rpc(access, method, params):
        status, _, text = send(url, body={"jsonrpc": "2.0", "id": 1, "method": method, "params": params},
                               headers={"Authorization": f"Bearer {access}", "Accept": "application/json, text/event-stream",
                                        "Origin": "https://claude.ai", "MCP-Protocol-Version": "2025-06-18"})
        check(status == 200, f"{method} answers")
        return json.loads(text)["result"]

    for method in ("none", "client_secret_post"):
        who, token = connect(method)
        rpc(token["access_token"], "initialize", {"protocolVersion": "2025-06-18", "capabilities": {},
                                                  "clientInfo": {"name": "check", "version": "1"}})
        tools = rpc(token["access_token"], "tools/list", {})["tools"]
        check(all({"readOnlyHint", "destructiveHint"} <= set(t.get("annotations", {})) for t in tools),
              f"all {len(tools)} tools declare readOnlyHint and destructiveHint")
        status, _, text = send(server["token_endpoint"], form={
            "grant_type": "refresh_token", "refresh_token": token["refresh_token"], "resource": url, **who})
        check(status == 200 and json.loads(text)["refresh_token"] != token["refresh_token"], "refresh token rotates")
        fresh = json.loads(text)
        # client_secret is sent even when empty: the MCP library's /revoke refuses a request without the field
        send(server["revocation_endpoint"], form={"token": fresh["refresh_token"], **who})
        check(send(url, body={}, headers={"Authorization": f"Bearer {fresh['access_token']}"})[0] == 401, "revoked token is refused")
    print("All connector checks passed.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
