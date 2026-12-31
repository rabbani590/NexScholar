"use client";
import { useState } from "react";
import { KeyRound } from "lucide-react";
import { type AnswerOf, api, items, useAction, useApi } from "./client";
import { Badge, Button, Card, Confirm, ErrorNote, Field, Input, Load, Notice } from "./kit";
import { dateTime } from "./format";

/** Keys for outside services. The server never sends a key back, only its last four characters. */
export function Integrations() {
  const q = useApi("/admin/integrations");
  return (
    <Load q={q}>
      {(d) => (
        <div className="space-y-6">
          {items(d).map((x) => (
            <Provider key={x.provider} first={x} />
          ))}
        </div>
      )}
    </Load>
  );
}

function Provider({ first }: { first: AnswerOf<"/admin/integrations">["items"][number] }) {
  const [x, setX] = useState(first),
    [secret, setSecret] = useState(""),
    [saved, setSaved] = useState(false);
  const path = `/admin/integrations/${x.provider}` as const;
  const test = useAction(async () => {
    setSaved(false);
    const t = await api.post(`${path}/test`);
    setX((o) => ({ ...o, last_test: t }));
  });
  const save = useAction(async () => {
    setSaved(false);
    const r = await api.put(path, { secret: secret.trim() });
    setSecret("");
    setX(r);
    setSaved(true);
  });
  const t = x.last_test;
  return (
    <Card
      title={
        <span className="flex flex-wrap items-center gap-2">
          <KeyRound className="size-5 text-primary" aria-hidden />
          {x.name}
          <Badge tone={x.configured ? "good" : "neutral"}>{x.configured ? "Key set" : "Not configured"}</Badge>
        </span>
      }
      description="The key is stored encrypted and is never shown again after you save it."
    >
      <div className="space-y-5">
        {x.configured && (
          <dl className="grid gap-x-8 text-sm sm:grid-cols-2">
            <div className="flex justify-between gap-4 border-b border-border py-2">
              <dt className="text-muted-foreground">Key in use</dt>
              <dd className="font-mono">{x.last4 ? `ends in ${x.last4}` : "Hidden"}</dd>
            </div>
            <div className="flex justify-between gap-4 border-b border-border py-2">
              <dt className="text-muted-foreground">Set from</dt>
              <dd>{x.source === "environment" ? "Server settings" : "This page"}</dd>
            </div>
            {x.updated_at && (
              <div className="flex justify-between gap-4 border-b border-border py-2">
                <dt className="text-muted-foreground">Last changed</dt>
                <dd className="text-right">
                  {dateTime(x.updated_at)}
                  {x.updated_by_email ? ` by ${x.updated_by_email}` : ""}
                </dd>
              </div>
            )}
          </dl>
        )}
        {x.configured && x.readable === false && (
          <Notice tone="bad" title="The saved key cannot be read">
            The server&apos;s encryption key has changed since it was saved. Enter the key again.
          </Notice>
        )}
        {saved && (
          <Notice tone="good" title="Key saved">
            Test the connection to check that it works.
          </Notice>
        )}
        {t && (
          <Notice tone={t.ok ? "good" : "bad"} title={t.ok ? "Connection works" : "Connection failed"}>
            {t.message}
            {t.at ? ` Tested ${dateTime(t.at)}.` : ""}
          </Notice>
        )}
        <ErrorNote error={save.error ?? test.error} />
        <form
          onSubmit={(e) => {
            e.preventDefault();
            save.run();
          }}
          className="flex flex-wrap items-end gap-3"
        >
          <Field label={x.configured ? "Replace the key" : "API key"} className="min-w-64 flex-1">
            <Input
              type="password"
              name="integration-secret"
              autoComplete="off"
              spellCheck={false}
              required
              value={secret}
              onChange={(e) => setSecret(e.target.value)}
              placeholder={x.provider === "anthropic" ? "sk-ant-…" : ""}
            />
          </Field>
          <Button type="submit" pending={save.pending} disabled={!secret.trim()}>
            {x.configured ? "Replace key" : "Save key"}
          </Button>
        </form>
        {x.configured && (
          <div className="flex flex-wrap gap-2">
            <Button variant="outline" pending={test.pending} onClick={() => test.run()}>
              Test connection
            </Button>
            {x.source === "saved" && (
              <Confirm
                size="md"
                label="Remove key"
                title="Remove this key?"
                body="Features that need it stop working, unless the server settings also hold a key."
                confirmLabel="Remove key"
                onConfirm={async () => {
                  setX(await api.del(path));
                  setSaved(false);
                }}
              />
            )}
          </div>
        )}
      </div>
    </Card>
  );
}
