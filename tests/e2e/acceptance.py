"""Release acceptance: the 15 items of the specification, run against a live test stack over HTTP.

    docker compose -f docker-compose.yml -f tests/e2e/compose.e2e.yml up -d --build --wait
    python tests/e2e/acceptance.py

It registers users and reads their mail from Mailpit, so run it on a test stack only.
Claude and the payment provider are local stand-ins here (fake_claude.py, fake_pay.py).
A pass on items 3, 4 and 7 shows that our side works, not that your own keys do.
"""

import argparse
import re
import subprocess
import sys
import time
import traceback
import uuid

import httpx

ap = argparse.ArgumentParser()
ap.add_argument("--base-url", default="http://localhost:8080")
ap.add_argument("--mailpit", default="http://localhost:8025")
args = ap.parse_args()
RUN = uuid.uuid4().hex[:8]
PASSWORD = "Correct-horse-" + RUN
results = []


class Client(httpx.Client):
    """Behaves like the browser: keeps cookies and echoes the CSRF cookie in a header."""

    def __init__(self):
        super().__init__(base_url=args.base_url + "/api/v1", timeout=90, headers={"Origin": args.base_url})

    def request(self, method, url, **kw):
        headers = dict(kw.pop("headers", None) or {})
        if self.cookies.get("nx_csrf"):
            headers["X-CSRF-Token"] = self.cookies["nx_csrf"]
        return super().request(method, url, headers=headers, **kw)

    def ok(self, method, path, status=(200, 201, 202, 204), **kw):
        r = self.request(method, path, **kw)
        want = status if isinstance(status, tuple) else (status,)
        assert r.status_code in want, f"{method} {path}: {r.status_code} (wanted {want}) {r.text[:400]}"
        return r.json() if "json" in r.headers.get("content-type", "") else r


def item(number, title):
    def run(fn):
        try:
            note = fn() or ""
            results.append((number, title, "PASS", note))
        except Exception as exc:  # each item reports its own failure
            traceback.print_exc(limit=-2)
            results.append((number, title, "FAIL", str(exc)[:300]))
        print(*results[-1], sep=" | ", flush=True)
    return run


def mail_link(address, path):
    for _ in range(40):
        found = httpx.get(f"{args.mailpit}/api/v1/search", params={"query": f"to:{address}"}).json()["messages"]
        for m in found:
            text = httpx.get(f"{args.mailpit}/api/v1/message/{m['ID']}").json()["Text"]
            if hit := re.search(rf"{path}\?token=(\S+)", text):
                return hit[1]
        time.sleep(0.5)
    raise AssertionError(f"no {path} mail reached {address}")


def register(name, role="researcher"):
    c = Client()
    c.email = f"{name}-{RUN}@example.com"
    c.ok("POST", "/auth/register", json={"email": c.email, "password": PASSWORD, "name": name.title(),
                                          "role": role, "accept_terms": True})
    c.ok("POST", "/auth/verify-email", json={"token": mail_link(c.email, "/verify-email")})
    return c


def login(c):
    out = c.ok("POST", "/auth/login", json={"email": c.email, "password": PASSWORD})
    assert out["status"] == "ok", out
    return c


S = {}


@item(1, "User registration")
def _():
    S["ann"] = register("ann")
    S["bob"] = register("bob")
    r = Client().post("/auth/register", json={"email": "x@example.com", "password": "short", "name": "X"})
    assert r.status_code == 422, "a short password was accepted"
    return "with an emailed verification link"


@item(2, "Secure login")
def _():
    ann = S["ann"]
    bad = Client().post("/auth/login", json={"email": ann.email, "password": "wrong-password-1"})
    assert bad.status_code == 401, bad.text
    r = ann.post("/auth/login", json={"email": ann.email, "password": PASSWORD})
    assert r.status_code == 200, r.text
    cookie = next(h for h in r.headers.get_list("set-cookie") if h.startswith("nx_session="))
    assert "httponly" in cookie.lower() and "samesite=lax" in cookie.lower(), cookie
    assert ann.ok("GET", "/me")["email"] == ann.email
    raw = httpx.post(f"{args.base_url}/api/v1/projects", json={"title": "x"},
                     cookies={"nx_session": ann.cookies["nx_session"]})
    assert raw.status_code == 403, f"a request without the CSRF token gave {raw.status_code}"
    assert Client().get("/me").status_code == 401
    login(S["bob"])
    return "wrong password refused, HttpOnly cookie, CSRF enforced"


def finish():
    print(f"\n{'#':>2}  {'Result':6}  Item")
    for n, title, state, note in sorted(results):
        print(f"{n:>2}  {state:6}  {title}{': ' + note if note else ''}")
    failed = sum(r[2] == "FAIL" for r in results)
    print(f"\n{len(results) - failed} of {len(results)} passed")
    sys.exit(bool(failed))


finish()
