"use client";
import { api, items, useAction, useApi } from "./client";
import { Button, Card, ErrorNote } from "./kit";
import { label } from "./format";

export function Invitations({ onChange }: { onChange?: () => void }) {
  const q = useApi("/institutions/invitations");
  const act = useAction(async (id: string, a: "accept" | "decline") => {
    await api.post(`/institutions/invitations/${id}/${a}`);
    q.reload();
    onChange?.();
  });
  if (!items(q.data).length) return null;
  return (
    <Card title="Institution invitations" className="mb-6">
      <ErrorNote error={act.error} />
      <ul className="divide-y divide-border">
        {items(q.data).map((i) => (
          <li key={i.id} className="flex flex-wrap items-center gap-3 py-3">
            <span className="min-w-0 flex-1">
              <span className="block font-medium">{i.institution_name}</span>
              <span className="text-sm text-muted-foreground">
                Join as {label(i.role).toLowerCase()}
                {i.has_seat ? ", with a Premium seat" : ""}
              </span>
            </span>
            <Button size="sm" disabled={act.pending} onClick={() => act.run(i.id, "accept")}>
              Accept
            </Button>
            <Button size="sm" variant="outline" disabled={act.pending} onClick={() => act.run(i.id, "decline")}>
              Decline
            </Button>
          </li>
        ))}
      </ul>
    </Card>
  );
}
