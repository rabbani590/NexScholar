/* eslint-disable @typescript-eslint/no-explicit-any */
"use client";
import { useState } from "react";
import { GitCompare, Plus } from "lucide-react";
import { api, qs, useAction } from "@/components/app/client";
import {
  Badge,
  Button,
  Card,
  Empty,
  ErrorNote,
  Field,
  Input,
  Modal,
  Notice,
  Table,
  Textarea,
  show,
} from "@/components/app/kit";
import { num } from "@/components/app/format";
import { Compare } from "./results";
import { type P, of, Remove } from "./shared";

export function Environments({ base, d, edits, reload }: P) {
  const rows = of(d, "environment"),
    [open, setOpen] = useState<"" | "add" | "compare">(""),
    [f, setF] = useState({ name: "", text: "", python: "", platform: "" });
  const add = useAction(async () => {
    await api.post(`${base}/environments`, { ...f, python: f.python || null, platform: f.platform || null });
    setOpen("");
    setF({ name: "", text: "", python: "", platform: "" });
    reload();
  });
  return (
    <Card
      flush
      title="Environments"
      description="The software and versions that a result was made with."
      actions={
        <div className="flex flex-wrap gap-2">
          {rows.length > 1 && (
            <Button size="sm" variant="outline" icon={GitCompare} onClick={() => setOpen("compare")}>
              Compare two
            </Button>
          )}
          {edits && (
            <Button size="sm" icon={Plus} onClick={() => setOpen("add")}>
              Add an environment
            </Button>
          )}
        </div>
      }
    >
      {rows.length ? (
        <Table
          caption="Environments"
          rows={rows}
          columns={[
            { key: "label", label: "ID" },
            { key: "title", label: "Name", className: "font-medium" },
            {
              key: "v",
              label: "Language",
              render: (r) =>
                [r.data.python && `Python ${r.data.python}`, r.data.r && `R ${r.data.r}`].filter(Boolean).join(", ") ||
                "Not given",
            },
            {
              key: "p",
              label: "Packages",
              render: (r) => (
                <details>
                  <summary className="cursor-pointer">{num(Object.keys(r.data.packages ?? {}).length)}</summary>
                  <p className="mt-1 max-w-md text-muted-foreground">
                    {Object.entries(r.data.packages ?? {})
                      .map(([k, v]) => `${k} ${v}`)
                      .join(", ")}
                  </p>
                </details>
              ),
            },
            {
              key: "w",
              label: "Without a version",
              render: (r) =>
                r.data.without_version?.length ? (
                  <Badge tone="warn">{r.data.without_version.join(", ")}</Badge>
                ) : (
                  "None"
                ),
            },
            {
              key: "x",
              label: "",
              align: "right",
              render: (r) => edits && <Remove base={base} r={r} reload={reload} />,
            },
          ]}
        />
      ) : (
        <Empty title="No environment recorded">Paste the output of pip freeze, conda list or sessionInfo().</Empty>
      )}
      <Modal wide open={open === "add"} onClose={() => setOpen("")} title="Add an environment">
        <form
          className="space-y-4"
          onSubmit={(e) => {
            e.preventDefault();
            add.run();
          }}
        >
          <Field label="Name">
            <Input
              required
              maxLength={300}
              placeholder="My laptop, March"
              value={f.name}
              onChange={(e) => setF({ ...f, name: e.target.value })}
            />
          </Field>
          <Field
            label="Packages"
            hint="Output of pip freeze, a requirements or conda file, or sessionInfo() of R. Only names and versions are kept."
          >
            <Textarea
              required
              rows={9}
              className="font-mono text-xs"
              value={f.text}
              onChange={(e) => setF({ ...f, text: e.target.value })}
            />
          </Field>
          <div className="grid gap-4 sm:grid-cols-2">
            <Field label="Python version">
              <Input maxLength={30} value={f.python} onChange={(e) => setF({ ...f, python: e.target.value })} />
            </Field>
            <Field label="Computer or system">
              <Input maxLength={200} value={f.platform} onChange={(e) => setF({ ...f, platform: e.target.value })} />
            </Field>
          </div>
          <ErrorNote error={add.error} />
          <Button type="submit" pending={add.pending}>
            Add
          </Button>
        </form>
      </Modal>
      <Modal wide open={open === "compare"} onClose={() => setOpen("")} title="Compare two environments">
        <Compare
          rows={rows}
          run={async (first, second) => {
            const r = await api.get(`${base}/environments/compare${qs({ first, second })}`);
            return r.same ? (
              <Notice tone="good">Both have the same versions.</Notice>
            ) : (
              <ul className="space-y-1 text-sm">
                {["python", "r", "platform"]
                  .filter((k) => r[k])
                  .map((k) => (
                    <li key={k}>
                      {k}: {show(r[k][0])} and {show(r[k][1])}
                    </li>
                  ))}
                {Object.entries(r.packages_changed).map(([k, v]: any) => (
                  <li key={k}>
                    <strong className="font-medium">{k}</strong> {v[0]} and {v[1]}
                  </li>
                ))}
                {!!r.packages_only_first.length && <li>Only in the first: {r.packages_only_first.join(", ")}</li>}
                {!!r.packages_only_second.length && <li>Only in the second: {r.packages_only_second.join(", ")}</li>}
              </ul>
            );
          }}
        />
      </Modal>
    </Card>
  );
}
