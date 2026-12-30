from app import email
from app.config import settings
from tests.institutions.test_institutions import accept, code, invite, make_university

I = "/api/v1/institutions"  # noqa: E741


async def test_invitation_email(admin, make_client, monkeypatch):
    sent = []

    async def send(to, subject, body):
        sent.append((to, subject, body))
        return "sent"

    monkeypatch.setattr(email, "send", send)
    uid, head, _ = await make_university(admin, make_client, name="Uni\nBcc: x@example.org")
    person = await make_client()
    assert (await invite(head, uid, person)).json()["email_queued"] is False
    assert sent == []  # not configured, and the answer says so

    monkeypatch.setattr(settings, "smtp_host", "smtp.example.org")
    monkeypatch.setattr(settings, "email_from", "NexScholar <no-reply@example.org>")
    member = (await head.get(f"{I}/{uid}/members", params={"q": person.user.email})).json()["items"][0]
    r = await head.post(f"{I}/{uid}/members/{member['id']}/resend")
    assert r.json()["email_queued"] is True
    to, subject, body = sent[0]
    assert to == person.user.email and "\n" not in subject and "/login" in body
    await accept(person)
    assert code(await head.post(f"{I}/{uid}/members/{member['id']}/resend")) == "already_accepted"
    stranger = await make_client()
    assert (await stranger.post(f"{I}/{uid}/members/{member['id']}/resend")).status_code == 404
    r = await admin.post(f"/api/v1/admin/institutions/{uid}/admins", json={"email": "new@example.org"})
    assert r.json()["email_queued"] is True and sent[1][0] == "new@example.org"
