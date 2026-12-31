"use client";
import type { Shape } from "@/lib/routes";
import { useState } from "react";
import { api, useAction, useApi } from "@/components/app/client";
import { Badge, Button, Card, ErrorNote, Field, Input, Load, Modal, Notice, PageHeader } from "@/components/app/kit";
import { useMe } from "@/components/app/session";
import { dateTime, label } from "@/components/app/format";

function Mfa() {
  const { me, reload } = useMe();
  const [setup, setSetup] = useState<Shape<"MfaSetupOut"> | null>(null),
    [code, setCode] = useState(""),
    [codes, setCodes] = useState<string[] | null>(null);
  const start = useAction(async () => setSetup(await api.post("/auth/mfa/setup")));
  const verify = useAction(async () => {
    const r = await api.post("/auth/mfa/verify", { code });
    setCodes(r.recovery_codes ?? []);
    setSetup(null);
    setCode("");
  });
  const uri = setup?.otpauth_uri;
  const [pw, setPw] = useState("");
  const off = useAction(async () => {
    await api.post("/auth/mfa/disable", { code, password: pw || null });
    setCode("");
    setPw("");
    reload();
  });
  return (
    <Card
      title={
        <span className="flex items-center gap-2">
          Two-step sign-in <Badge tone={me.mfa_enabled ? "good" : "neutral"}>{me.mfa_enabled ? "On" : "Off"}</Badge>
        </span>
      }
      description="Use a code from an authenticator app when you sign in. Administrators must have this on."
    >
      {codes ? (
        <div className="space-y-4">
          <Notice tone="good" title="Two-step sign-in is on">
            {codes.length
              ? "Keep these recovery codes somewhere safe. Each works once if you lose your phone, and they are not shown again."
              : "You will be asked for a code the next time you sign in."}
          </Notice>
          {!!codes.length && <pre className="rounded-md bg-muted p-4 text-sm leading-7">{codes.join("\n")}</pre>}
          <Button
            onClick={() => {
              setCodes(null);
              reload();
            }}
          >
            Done
          </Button>
        </div>
      ) : setup ? (
        <form
          className="space-y-4"
          onSubmit={(e) => {
            e.preventDefault();
            verify.run();
          }}
        >
          <p className="text-sm">
            Type this key into your authenticator app:{" "}
            <code className="rounded bg-muted px-1.5 py-0.5 break-all">{setup.secret}</code>
          </p>
          {uri && (
            <a href={uri} className="text-sm text-link underline underline-offset-2 hover:decoration-2">
              Open in an authenticator app on this device
            </a>
          )}
          <Field label="6-digit code">
            <Input
              required
              inputMode="numeric"
              autoComplete="one-time-code"
              pattern="[0-9]{6}"
              className="max-w-40"
              value={code}
              onChange={(e) => setCode(e.target.value)}
            />
          </Field>
          <ErrorNote error={verify.error} />
          <Button type="submit" pending={verify.pending}>
            Turn on
          </Button>
        </form>
      ) : (
        <>
          <ErrorNote error={start.error} />
          {me.mfa_enabled ? (
            <form
              className="space-y-4"
              onSubmit={(e) => {
                e.preventDefault();
                off.run();
              }}
            >
              <p className="text-sm text-muted-foreground">
                To turn it off, enter a current code{me.has_password ? " and your password" : ""}.
              </p>
              <div className="grid max-w-md grid-cols-2 gap-3">
                <Input
                  aria-label="Code"
                  required
                  inputMode="numeric"
                  autoComplete="one-time-code"
                  placeholder="Code"
                  value={code}
                  onChange={(e) => setCode(e.target.value)}
                />
                {me.has_password && (
                  <Input
                    aria-label="Password"
                    type="password"
                    required
                    autoComplete="current-password"
                    placeholder="Password"
                    value={pw}
                    onChange={(e) => setPw(e.target.value)}
                  />
                )}
              </div>
              <ErrorNote error={off.error} />
              <Button type="submit" variant="outline" pending={off.pending}>
                Turn off
              </Button>
            </form>
          ) : (
            <Button className="mt-2" pending={start.pending} onClick={() => start.run()}>
              Set up
            </Button>
          )}
        </>
      )}
    </Card>
  );
}
function Password() {
  const { me, reload } = useMe();
  const [f, setF] = useState({ current: "", next: "" }),
    [ok, setOk] = useState("");
  const go = useAction(async () => {
    const r = await api.post("/auth/change-password", { current_password: f.current || null, new_password: f.next });
    setOk(r.message);
    setF({ current: "", next: "" });
    reload();
  });
  return (
    <Card
      title={me.has_password ? "Change password" : "Set a password"}
      description="Your other devices are signed out when it changes."
    >
      <form
        className="space-y-4"
        onSubmit={(e) => {
          e.preventDefault();
          setOk("");
          go.run();
        }}
      >
        {me.has_password && (
          <Field label="Current password">
            <Input
              type="password"
              required
              autoComplete="current-password"
              value={f.current}
              onChange={(e) => setF({ ...f, current: e.target.value })}
            />
          </Field>
        )}
        <Field label="New password" hint="At least 10 characters.">
          <Input
            type="password"
            required
            minLength={10}
            maxLength={128}
            autoComplete="new-password"
            value={f.next}
            onChange={(e) => setF({ ...f, next: e.target.value })}
          />
        </Field>
        <ErrorNote error={go.error} />
        {ok && <Notice tone="good">{ok}</Notice>}
        <Button type="submit" pending={go.pending}>
          Save password
        </Button>
      </form>
    </Card>
  );
}
function Sessions() {
  const q = useApi("/auth/sessions");
  const end = useAction(async (id: string) => {
    await api.del(`/auth/sessions/${id}`);
    q.reload();
  });
  return (
    <Card title="Where you are signed in">
      <ErrorNote error={end.error} />
      <Load q={q}>
        {(d) => (
          <ul className="-my-3 divide-y divide-border">
            {d.map((s) => (
              <li key={s.id} className="flex items-center gap-3 py-3 text-sm">
                <span className="min-w-0 flex-1">
                  <span className="block truncate">{s.user_agent ?? "Unknown device"}</span>
                  <span className="text-muted-foreground">Last used {dateTime(s.last_seen_at)}</span>
                </span>
                {s.current ? (
                  <Badge tone="good">This device</Badge>
                ) : (
                  <Button size="sm" variant="outline" disabled={end.pending} onClick={() => end.run(s.id)}>
                    Sign out
                  </Button>
                )}
              </li>
            ))}
          </ul>
        )}
      </Load>
    </Card>
  );
}
function ChangeEmail() {
  const { me } = useMe();
  const [f, setF] = useState({ email: "", password: "" }),
    [sent, setSent] = useState<{ email_delivery: string } | null>(null);
  const go = useAction(async () => {
    setSent(await api.post("/auth/change-email", { new_email: f.email, password: f.password || null }));
    setF({ email: "", password: "" });
  });
  return (
    <Card
      title="Change email address"
      description="We send a link to the new address. Your account keeps the present one until you open it."
    >
      <form
        className="space-y-4"
        onSubmit={(e) => {
          e.preventDefault();
          setSent(null);
          go.run();
        }}
      >
        <Field label="New email address">
          <Input
            type="email"
            required
            autoComplete="email"
            value={f.email}
            onChange={(e) => setF({ ...f, email: e.target.value })}
          />
        </Field>
        {me.has_password && (
          <Field label="Your password">
            <Input
              type="password"
              required
              autoComplete="current-password"
              value={f.password}
              onChange={(e) => setF({ ...f, password: e.target.value })}
            />
          </Field>
        )}
        <ErrorNote error={go.error} />
        {sent &&
          (/not_conf|fail/.test(sent.email_delivery) ? (
            <Notice tone="warn" title="Not configured">
              Email is not set up on this server yet, so no link was sent and your address has not changed.
            </Notice>
          ) : (
            <Notice tone="good">If this address can be used, a link to confirm it is on its way.</Notice>
          ))}
        <Button type="submit" pending={go.pending}>
          Send link
        </Button>
      </form>
    </Card>
  );
}

export default function Account() {
  const { me, reload } = useMe();
  const [name, setName] = useState(me.name),
    [aff, setAff] = useState(me.affiliation ?? ""),
    [ok, setOk] = useState(false),
    [open, setOpen] = useState(false),
    [confirm, setConfirm] = useState(""),
    [pw, setPw] = useState("");
  const save = useAction(async () => {
    await api.patch("/me", { name, affiliation: aff });
    setOk(true);
    reload();
  });
  const del = useAction(async () => {
    await api.del("/me", { password: pw || null, confirm: confirm as "DELETE" });
    window.location.replace("/");
  });
  return (
    <>
      <PageHeader title="Account settings" />
      <div className="max-w-2xl space-y-6">
        <Card title="Profile">
          <form
            className="space-y-4"
            onSubmit={(e) => {
              e.preventDefault();
              save.run();
            }}
          >
            <Field label="Name">
              <Input
                required
                maxLength={200}
                value={name}
                onChange={(e) => {
                  setOk(false);
                  setName(e.target.value);
                }}
              />
            </Field>
            <Field label="University or organisation">
              <Input
                maxLength={300}
                value={aff}
                onChange={(e) => {
                  setOk(false);
                  setAff(e.target.value);
                }}
              />
            </Field>
            <Field label="Email">
              <Input value={me.email} disabled />
            </Field>
            <p className="flex gap-2 text-sm text-muted-foreground">
              Account type: {label(me.role)} {me.email_verified && <Badge tone="good">Email verified</Badge>}
            </p>
            <ErrorNote error={save.error} />
            <div className="flex items-center gap-3">
              <Button type="submit" pending={save.pending}>
                Save
              </Button>
              {ok && (
                <span role="status" className="text-sm text-muted-foreground">
                  Saved
                </span>
              )}
            </div>
          </form>
        </Card>
        <ChangeEmail />
        <Password />
        <Mfa />
        <Sessions />
        <Card
          title="Delete account"
          description="This removes your profile, projects, documents, conversations and thesis chapters for good. Cancel an active subscription first."
        >
          <Button variant="danger" onClick={() => setOpen(true)}>
            Delete my account
          </Button>
        </Card>
      </div>
      <Modal open={open} onClose={() => setOpen(false)} title="Delete your account?">
        <form
          className="space-y-4"
          onSubmit={(e) => {
            e.preventDefault();
            del.run();
          }}
        >
          <p className="text-sm text-muted-foreground">
            Export anything you want to keep first. This cannot be undone.
          </p>
          <Field
            label="Password"
            hint={me.has_password ? undefined : "Your account has no password, so leave this empty."}
          >
            <Input type="password" autoComplete="current-password" value={pw} onChange={(e) => setPw(e.target.value)} />
          </Field>
          <Field label="Type DELETE to confirm">
            <Input value={confirm} onChange={(e) => setConfirm(e.target.value)} />
          </Field>
          <ErrorNote error={del.error} />
          <div className="flex justify-end gap-2">
            <Button variant="outline" onClick={() => setOpen(false)}>
              Keep my account
            </Button>
            <Button type="submit" variant="danger" disabled={confirm !== "DELETE"} pending={del.pending}>
              Delete permanently
            </Button>
          </div>
        </form>
      </Modal>
    </>
  );
}
