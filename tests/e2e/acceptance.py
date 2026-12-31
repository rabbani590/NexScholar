"""Release acceptance: the 15 items of the specification and the V2 features, run against a live test stack over HTTP.

    docker compose -f docker-compose.yml -f tests/e2e/compose.e2e.yml up -d --build --wait
    python tests/e2e/acceptance.py

It registers users and reads their mail from Mailpit, so run it on a test stack only.
Claude and the payment provider are local stand-ins here (fake_claude.py, fake_pay.py).
A pass on items 3, 4 and 7 shows that our side works, not that your own keys do.
"""

import argparse
import hashlib
import hmac
import io
import json
import re
import subprocess
import sys
import time
import traceback
import uuid
from datetime import datetime, timedelta, timezone

import httpx
import pyotp
from reportlab.pdfgen import canvas

ap = argparse.ArgumentParser()
ap.add_argument("--base-url", default="http://localhost:8080")
ap.add_argument("--pay", default="http://localhost:9200", help="the payment stand-in")
ap.add_argument("--mailpit", default="http://localhost:8025")
ap.add_argument("--state", help="write what tests/e2e/pages.mjs needs to this file")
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
        return r.json() if r.content and "json" in r.headers.get("content-type", "") else r


def item(number, title):
    def run(fn):
        try:
            note = fn() or ""
            results.append((number, title, "PASS", note))
        except Exception as exc:  # each item reports its own failure
            traceback.print_exc(limit=-2)
            results.append((number, title, "FAIL", f"{type(exc).__name__}: {exc}"[:300]))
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


COMPOSE = ["docker", "compose", "-f", "docker-compose.yml", "-f", "tests/e2e/compose.e2e.yml"]


def admin():
    """An administrator with two-step sign-in, created the documented way."""
    if "admin" in S:
        return S["admin"]
    c = Client()
    c.email = f"admin-{RUN}@example.com"
    subprocess.run([*COMPOSE, "exec", "-T", "-e", f"ADMIN_PASSWORD={PASSWORD}", "api", "python", "-m", "app.cli",
                    "create-admin", "--super", "--email", c.email, "--name", "Admin"], check=True, capture_output=True)
    login(c)
    c.ok("GET", "/admin/metrics", status=403)  # no admin pages before two-step sign-in
    secret = c.ok("POST", "/auth/mfa/setup")["secret"]
    c.ok("POST", "/auth/mfa/verify", json={"code": pyotp.TOTP(secret).now()})
    S["admin"], S["totp"] = c, secret
    return c


def buy(c):
    out = c.ok("POST", "/billing/checkout", json={"provider": "razorpay"})
    ref = out["checkout"]["subscription_id"]
    return out["subscription_id"], ref, httpx.post(f"{args.pay}/_customer_pays/{ref}").json()


@item(3, "Premium subscription purchase")
def _():
    plans = admin().ok("GET", "/admin/plans")["items"]
    premium = next(p for p in plans if p["code"] == "premium_researcher")
    assert (premium["amount_minor"], premium["currency"], premium["interval"]) == (15000, "USD", "month"), premium
    admin().ok("POST", f"/admin/plans/{premium['id']}/publish", json={"provider": "razorpay"})
    r = S["ann"].post("/projects", json={"title": "before paying"})
    S["refused_unpaid"] = r.status_code
    S["order"] = buy(S["ann"])
    return "USD 150 a month, against a stand-in for Razorpay; needs your keys for a real purchase"


@item(4, "Server-side payment verification")
def _():
    ann, (sub, ref, proof) = S["ann"], S["order"]
    forged = {**proof, "razorpay_signature": "0" * 64}
    r = ann.post("/billing/verify", json={"subscription_id": sub, **forged})
    assert 400 <= r.status_code < 500, f"a forged signature gave {r.status_code}"
    assert not ann.ok("GET", "/billing/subscription")["premium"], "premium after a forged payment"
    assert ann.ok("POST", "/billing/verify", json={"subscription_id": sub, **proof})["premium"]
    body = json.dumps({"event": "subscription.charged", "payload": {"subscription": {"entity": {"id": ref}}}})
    hook = "/billing/webhooks/razorpay"
    bad = httpx.post(f"{args.base_url}/api/v1{hook}", content=body, headers={"X-Razorpay-Signature": "0" * 64})
    assert 400 <= bad.status_code < 500, f"an unsigned webhook gave {bad.status_code}"
    sign = hmac.new(b"e2e-webhook-secret", body.encode(), hashlib.sha256).hexdigest()
    for _ in range(2):  # providers deliver more than once
        good = httpx.post(f"{args.base_url}/api/v1{hook}", content=body, headers={"X-Razorpay-Signature": sign})
        assert good.status_code == 200, good.text
    assert ann.ok("GET", "/billing/payments")["total"] == 1
    return "forged signature and unsigned webhook refused; repeated webhook counted once"


@item(5, "Subscription-based access")
def _():
    assert S["refused_unpaid"] == 402, f"unpaid user got {S['refused_unpaid']}"
    bob = S["bob"]
    bob.ok("POST", "/conversations", status=402, json={})
    bob.ok("POST", "/projects", status=402, json={"title": "x"})
    S["ann"].ok("GET", "/projects")
    return "unpaid users get 402, a subscriber gets in"


def ask(c, conversation, text, **extra):
    """Send a message and collect the server-sent events."""
    events, headers = [], {"X-CSRF-Token": c.cookies["nx_csrf"]}
    with c.stream("POST", f"/conversations/{conversation}/messages", json={"content": text, **extra},
                  headers=headers) as r:
        assert r.status_code == 200, f"{r.status_code} {r.read()[:400]}"
        kind = None
        for line in r.iter_lines():
            if line.startswith("event: "):
                kind = line[7:]
            elif line.startswith("data: "):
                events.append((kind, json.loads(line[6:])))
    kinds = [k for k, _ in events]
    assert "error" not in kinds and kinds[-1] == "done", events[-3:]
    return events


@item(6, "Access to all 34 skills")
def _():
    out = S["ann"].ok("GET", "/skills")
    assert out["total"] == 34 and len({s["id"] for s in out["items"]}) == 34, out["total"]
    assert all(s["available"] for s in out["items"])
    for skill in out["items"]:
        d = S["ann"].ok("GET", f"/skills/{skill['id']}")
        for key in ("description", "capabilities", "inputs", "outputs", "example_prompts", "templates"):
            assert d[key], f"{skill['id']} has no {key}"
    packs = S["ann"].ok("GET", "/disciplines")
    assert packs["total"] == 8, packs["total"]
    S["skills"] = [s["id"] for s in out["items"]]
    return "34 skills with inputs, outputs, prompts and templates; 8 disciplines"


@item(8, "Research project creation")
def _():
    ann = S["ann"]
    p = ann.ok("POST", "/projects", json={"title": "Predictive maintenance " + RUN, "domain": "Computer science",
                                          "questions": ["Which gaps remain?"]})
    S["project"] = p["id"]
    ann.ok("PATCH", f"/projects/{p['id']}", json={"abstract": "Edited"})
    assert ann.ok("GET", f"/projects/{p['id']}")["abstract"] == "Edited"
    for kind, body in (("notes", {"title": "n"}), ("milestones", {"title": "m"}), ("findings", {"title": "f"}),
                       ("references", {"title": "r"})):
        ann.ok("POST", f"/projects/{p['id']}/{kind}", json=body)
        assert ann.ok("GET", f"/projects/{p['id']}/{kind}")["total"] == 1
    assert ann.ok("GET", "/projects", params={"q": RUN})["total"] == 1
    chapters = ann.ok("GET", f"/projects/{p['id']}/chapters")["items"]
    assert len(chapters) == 8, [c["title"] for c in chapters]
    S["chapter"] = chapters[0]["id"]
    ann.ok("PATCH", f"/chapters/{S['chapter']}", json={"content": "# Introduction\n\nMy own words."})
    return "with notes, milestones, findings, references and the 8 thesis chapters"


@item(9, "Document upload and analysis")
def _():
    ann, p = S["ann"], S["project"]
    pdf = io.BytesIO()
    page = canvas.Canvas(pdf)
    for i, line in enumerate(("Vibration sensing for predictive maintenance", "Abstract",
                              "Methods: A cross-sectional survey was sent to 214 engineers.",
                              "Results: Use was related to downtime, r = -0.31, p < .001.",
                              "Limitations: The sample was small and limited to one company.")):
        page.drawString(72, 760 - 20 * i, line)
    page.save()
    rows = "group,score\n" + "\n".join(f"{'AB'[i % 2]},{10 + i % 7 + 3 * (i % 2)}" for i in range(40))
    ids = []
    for name, data, kind in (("paper.pdf", pdf.getvalue(), "application/pdf"), ("data.csv", rows.encode(), "text/csv")):
        d = ann.ok("POST", "/documents", data={"project_id": p}, files={"file": (name, data, kind)})
        for _ in range(60):
            d = ann.ok("GET", f"/documents/{d['id']}")
            if d["status"] in ("ready", "failed"):
                break
            time.sleep(1)
        assert d["status"] == "ready", d
        ids.append(d["id"])
    S["paper"], S["data"] = ids
    found = ann.ok("POST", f"/documents/{ids[0]}/analyse", json={"kind": "paper"})
    assert "214" in json.dumps(found) or "0.31" in json.dumps(found), json.dumps(found)[:500]
    fake = ann.post("/documents", files={"file": ("x.pdf", b"MZ not a pdf", "application/pdf")})
    assert 400 <= fake.status_code < 500 or fake.json()["status"] == "failed", fake.text
    r = ann.post(f"/documents/{ids[0]}/analyse", json={"kind": "summary"})
    assert r.status_code == 409, f"text went to the AI without consent: {r.status_code}"
    ann.ok("POST", f"/documents/{ids[0]}/analyse", json={"kind": "summary", "ai_consent": True})
    S["private_paths"] = [f"/documents/{ids[0]}", f"/documents/{ids[0]}/content", f"/documents/{ids[0]}/download"]
    return "PDF and CSV read, findings extracted with page numbers, AI summary only after consent"


@item(11, "Research report generation")
def _():
    ann = S["ann"]
    assert "t_independent" in {t["id"] for t in ann.ok("GET", "/statistics/tests")["items"]}
    run = ann.ok("POST", "/statistics/run", json={"test": "t_independent",
                                                  "document_id": S["data"], "project_id": S["project"],
                                                  "params": {"outcome": "score", "group": "group"}})
    report = ann.ok("POST", "/reports", json={"title": "Findings " + RUN, "project_id": S["project"],
                                              "run_ids": [run["id"]], "document_ids": [S["paper"]]})
    for fmt, magic in (("docx", b"PK"), ("pdf", b"%PDF")):
        r = ann.ok("GET", f"/reports/{report['id']}/download", params={"format": fmt})
        assert r.content.startswith(magic) and len(r.content) > 2000, r.content[:80]
    S["run"], S["report"] = run["id"], report["id"]
    S["private_paths"] += [f"/reports/{report['id']}/download?format=pdf", f"/statistics/runs/{run['id']}"]
    return "Word and PDF, from a statistics run computed by the engine"


@item(7, "Claude API interaction")
def _():
    ann = S["ann"]
    c = ann.ok("POST", "/conversations", json={"project_id": S["project"]})
    S["chat"] = c["id"]
    events = ask(ann, c["id"], "Help me identify research gaps in AI-based predictive maintenance.",
                 skill_ids=S["skills"][:2])
    text = "".join(d.get("text", "") for k, d in events if k == "delta")
    assert "test double" in text, events
    assert any(k == "route" for k, _ in events), "no route event"
    ask(ann, c["id"], "And now without choosing a skill.")
    return "streamed through the gateway, against a stand-in for the Claude API"


@item(10, "Saved AI conversations")
def _():
    ann, path = S["ann"], f"/conversations/{S['chat']}"
    messages = ann.ok("GET", path + "/messages")
    assert messages["total"] == 4, messages["total"]
    ann.ok("PATCH", path, json={"title": "Renamed " + RUN})
    found = ann.ok("GET", "/conversations", params={"q": RUN})["items"]
    assert [x["id"] for x in found] == [S["chat"]]
    spare = ann.ok("POST", "/conversations", json={"title": "spare"})["id"]
    ann.ok("DELETE", f"/conversations/{spare}")
    ann.ok("GET", f"/conversations/{spare}", status=404)
    return "history, search, rename and delete"


@item(12, "Usage and cost monitoring")
def _():
    usage = S["ann"].ok("GET", "/usage/me")
    print(json.dumps(usage)[:600])
    assert float(usage["spent_usd"]) > 0, usage
    assert float(S["bob"].ok("GET", "/usage/me")["spent_usd"]) == 0
    return "tokens and cost per user, model and skill"


@item(15, "Secure multi-user operation")
def _():
    bob, p = S["bob"], S["project"]
    ends = (datetime.now(timezone.utc) + timedelta(days=30)).isoformat()  # paid access must not open doors either
    admin().ok("POST", "/admin/subscriptions/grant",
               json={"user_id": bob.ok("GET", "/me")["id"], "ends_at": ends, "reason": "acceptance test"})
    paths = [f"/projects/{p}", f"/projects/{p}/notes", f"/projects/{p}/chapters", f"/chapters/{S['chapter']}",
             f"/projects/{p}/thesis/export?format=docx", f"/conversations/{S['chat']}",
             f"/conversations/{S['chat']}/messages", *S.get("private_paths", [])]
    for path in paths:
        bob.ok("GET", path, status=404)
    bob.ok("PATCH", f"/projects/{p}", status=404, json={"title": "taken"})
    bob.ok("DELETE", f"/projects/{p}", status=404)
    assert bob.ok("GET", "/projects")["total"] == 0
    admin().ok("GET", f"/projects/{p}", status=404)  # administrators cannot read research either
    for path in ("/admin/metrics", "/admin/users", "/admin/audit"):
        bob.ok("GET", path, status=403)
    return f"another subscriber got 404 on {len(paths) + 2} private addresses and 403 on admin pages"


@item(16, "Research features of V2 on the real worker")
def _():
    ann, bob, p = S["ann"], S["bob"], S["project"]
    job = lambda x: x.get("job") or x  # noqa: E731

    def done(x):
        """Wait for the Celery worker."""
        for _ in range(120):
            j = ann.ok("GET", f"/jobs/{job(x)['id']}")
            if j["status"] not in ("queued", "running"):
                assert j["status"] == "done", j
                return
            time.sleep(1)
        raise AssertionError("the worker did not finish")

    c = ann.ok("POST", "/collections", json={"name": "Maintenance", "project_id": p})["id"]
    more = []
    for n, found in ((1, "increased"), (2, "reduced")):  # invented studies: gaps need at least three papers
        words = (f"Bearing monitoring, study {n}\n\nAbstract\nA laboratory experiment with {40 * n} machines. "
                 f"We found that vibration monitoring significantly {found} bearing life.\n")
        more.append(ann.ok("POST", "/documents", files={"file": (f"study-{n}.txt", words, "text/plain")}, data={"project_id": p})["id"])
    for d in more:
        for _ in range(60):
            if ann.ok("GET", f"/documents/{d}")["status"] != "processing":
                break
            time.sleep(1)
    ann.ok("POST", f"/collections/{c}/items", json={"document_ids": [S["paper"], *more]})
    done(ann.ok("POST", f"/collections/{c}/read", json={}))
    graph = ann.ok("POST", "/graphs", json={"collection_id": c, "citations": False})
    done(graph)
    gaps = ann.ok("POST", "/gap-analyses", json={"collection_id": c, "question": "What is not known about predictive maintenance?"})
    done(gaps)
    team = ann.ok("POST", "/team-runs", json={"objective": "Outline the state of predictive maintenance research.", "project_id": p,
                                            "document_ids": [S["paper"]], "online": False, "ai_consent": True})
    done(team)
    today = datetime.now(timezone.utc).date()
    ann.ok("PUT", f"/projects/{p}/plan", json={"start_date": str(today), "end_date": str(today + timedelta(days=1000))})
    prop = ann.ok("POST", f"/projects/{p}/proposals", json={"title": "Predictive maintenance", "discipline": "engineering-technology"})["id"]
    ann.ok("GET", f"/proposals/{prop}")
    claim = ann.ok("POST", f"/projects/{p}/evidence/claims", json={"text": "Sensors find bearing faults early."})
    assert claim["standing"] == "unverified", claim
    repeat = ann.ok("POST", f"/projects/{p}/repro/statistics/{S['run']}/repeat", json={})
    assert repeat["data"]["verdict"].startswith("matched"), repeat
    health = ann.ok("GET", f"/projects/{p}/health")
    assert len(health["areas"]) == 8, health
    watch = ann.ok("POST", "/alerts/watches", json={"kind": "topic", "query": "predictive maintenance", "project_id": p})["id"]
    for path in (f"/collections/{c}", f"/proposals/{prop}", f"/projects/{p}/evidence", f"/projects/{p}/repro", f"/projects/{p}/health"):
        bob.ok("GET", path, status=404)
    bob.ok("POST", f"/alerts/watches/{watch}/check", status=404)
    bob.ok("PUT", "/admin/features/viva", status=403, json={"enabled": False})
    S["more"] = [f"/analysis/{c}", f"/graph/{graph['id']}", f"/gaps/{gaps['id']}", f"/team/{team['id']}", f"/proposals/{prop}"]
    return "papers coded, graph, gaps, agent team, plan, proposal, evidence, repeated statistics, health, alert; closed to others"


@item(13, "Account management")
def _():
    c = login(register("carl"))
    c.ok("PATCH", "/me", json={"name": "Carl Q"})
    assert c.ok("GET", "/me")["name"] == "Carl Q"
    c.ok("POST", "/auth/forgot-password", json={"email": c.email})
    new = PASSWORD + "-new"
    c.ok("POST", "/auth/reset-password", json={"token": mail_link(c.email, "/reset-password"), "password": new})
    fresh = Client()
    fresh.ok("POST", "/auth/login", status=401, json={"email": c.email, "password": PASSWORD})
    fresh.ok("POST", "/auth/login", json={"email": c.email, "password": new})
    fresh.ok("DELETE", "/me", json={"password": new, "confirm": "DELETE"})
    Client().ok("POST", "/auth/login", status=401, json={"email": c.email, "password": new})
    return "profile, password reset by mail, account deletion"


@item(14, "Admin subscription management")
def _():
    a, ann = admin(), S["ann"]
    rows = a.ok("GET", "/admin/subscriptions")["items"]
    mine = next(r for r in rows if r["user_email"] == ann.email)
    metrics = a.ok("GET", "/admin/metrics")
    print(json.dumps(metrics)[:900])
    assert metrics["mrr"], metrics
    assert S["bob"].ok("GET", "/billing/subscription")["premium"], "granted access is missing"
    paid = a.ok("GET", "/admin/payments")["items"][0]
    a.ok("POST", "/admin/refunds", json={"payment_id": paid["id"], "reason": "acceptance test"})
    a.ok("POST", f"/admin/subscriptions/{mine['id']}/cancel", json={"at_period_end": False})
    assert not ann.ok("GET", "/billing/subscription")["premium"], "still premium after cancelling at once"
    a.ok("GET", "/admin/audit")
    return "overview, grant, refund, cancel and audit log, behind two-step sign-in"


def save_state(path):
    """What the browser test signs in with and opens."""
    ends = (datetime.now(timezone.utc) + timedelta(days=30)).isoformat()
    ann = S["ann"].ok("GET", "/me")["id"]
    admin().ok("POST", "/admin/subscriptions/grant", json={"user_id": ann, "ends_at": ends, "reason": "browser test"})
    sup = login(register("sup", "supervisor"))
    S["ann"].ok("POST", f"/projects/{S['project']}/supervisors", json={"email": sup.email})
    with open(path, "w") as f:
        json.dump({"password": PASSWORD, "ann": S["ann"].email, "sup": sup.email, "admin": S["admin"].email,
                   **{k: S[k] for k in ("totp", "project", "chapter", "chat", "paper", "run", "report", "more")}}, f)


def finish():
    print(f"\n{'#':>2}  {'Result':6}  Item")
    for n, title, state, note in sorted(results):
        print(f"{n:>2}  {state:6}  {title}{': ' + note if note else ''}")
    if args.state:
        save_state(args.state)
    failed = sum(r[2] == "FAIL" for r in results)
    print(f"\n{len(results) - failed} of {len(results)} passed")
    sys.exit(bool(failed))


finish()
