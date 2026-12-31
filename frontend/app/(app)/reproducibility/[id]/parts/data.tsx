/* eslint-disable @typescript-eslint/no-explicit-any */
"use client";
import { useState } from "react";
import { GitCompare, Plus } from "lucide-react";
import { api, items, useAction, useApi } from "@/components/app/client";
import {
  Button,
  Card,
  Check,
  Empty,
  ErrorNote,
  Field,
  Input,
  Modal,
  Select,
  Table,
  Textarea,
  show,
} from "@/components/app/kit";
import { num } from "@/components/app/format";
import { Compare } from "./results";
import { ORIGIN, type P, of, named, Remove } from "./shared";

export function Data({ base, d, edits, reload, project }: P) {
  const rows = of(d, "dataset"),
    docs = useApi(edits ? `/documents?project_id=${project}&limit=100` : null),
    files = items(docs.data).filter((x) => [".csv", ".xlsx"].includes(x.ext)),
    [open, setOpen] = useState<"" | "add" | "compare">(""),
    [f, setF] = useState({ document_id: "", name: "", parent: "", note: "" }),
    [key, setKey] = useState(""),
    [values, setValues] = useState(false);
  const add = useAction(async () => {
    await api.post(`${base}/datasets`, { ...f, parent: f.parent || null });
    setOpen("");
    setF({ document_id: "", name: "", parent: "", note: "" });
    reload();
  });
  return (
    <Card
      flush
      title="Data versions"
      description="Each version has a fingerprint, so a changed file is always noticed."
      actions={
        <div className="flex flex-wrap gap-2">
          {rows.length > 1 && (
            <Button size="sm" variant="outline" icon={GitCompare} onClick={() => setOpen("compare")}>
              Compare two
            </Button>
          )}
          {edits && (
            <Button size="sm" icon={Plus} onClick={() => setOpen("add")}>
              Register a file
            </Button>
          )}
        </div>
      }
    >
      {rows.length ? (
        <Table
          caption="Data versions"
          rows={rows}
          columns={[
            { key: "label", label: "ID" },
            {
              key: "title",
              label: "Name",
              render: (r) => (
                <>
                  <span className="font-medium">{r.title}</span>
                  {r.note && <span className="block text-muted-foreground">{r.note}</span>}
                </>
              ),
            },
            {
              key: "s",
              label: "Size",
              render: (r) => `${num(r.data.rows)} rows, ${num(r.data.columns?.length)} columns`,
            },
            { key: "p", label: "Made from", render: (r) => show(r.data.parent) },
            {
              key: "h",
              label: "Fingerprint",
              render: (r) => <code className="text-xs">{r.data.sha256?.slice(0, 16)}</code>,
            },
            { key: "o", label: "Known by", render: (r) => ORIGIN[r.origin] },
            {
              key: "x",
              label: "",
              align: "right",
              render: (r) => edits && <Remove base={base} r={r} reload={reload} />,
            },
          ]}
        />
      ) : (
        <Empty title="No data registered">
          Register the raw file first, then each cleaned version with the one that it was made from.
        </Empty>
      )}
      <Modal open={open === "add"} onClose={() => setOpen("")} title="Register a data file">
        <form
          className="space-y-4"
          onSubmit={(e) => {
            e.preventDefault();
            add.run();
          }}
        >
          <Field label="File" hint="CSV and Excel files that were uploaded to this project under Documents.">
            <Select
              required
              placeholder="Choose a file"
              options={files.map((x) => ({ value: x.id, label: x.filename }))}
              value={f.document_id}
              onChange={(e) => setF({ ...f, document_id: e.target.value })}
            />
          </Field>
          <Field label="Name" hint="Left empty, the file name is used.">
            <Input maxLength={300} value={f.name} onChange={(e) => setF({ ...f, name: e.target.value })} />
          </Field>
          {!!rows.length && (
            <Field label="Made from">
              <Select
                placeholder="It is raw data"
                options={named(rows)}
                value={f.parent}
                onChange={(e) => setF({ ...f, parent: e.target.value })}
              />
            </Field>
          )}
          <Field label="What was changed, and why">
            <Textarea rows={3} maxLength={2000} value={f.note} onChange={(e) => setF({ ...f, note: e.target.value })} />
          </Field>
          <ErrorNote error={add.error} />
          <Button type="submit" pending={add.pending}>
            Register
          </Button>
        </form>
      </Modal>
      <Modal wide open={open === "compare"} onClose={() => setOpen("")} title="Compare two versions">
        <Compare
          rows={rows}
          extra={
            <>
              <Field label="Column that identifies a row" hint="Needed to see changed cells.">
                <Input value={key} onChange={(e) => setKey(e.target.value)} />
              </Field>
              <Check
                label="Show the values. Rows can describe people, so do this only when you need it."
                checked={values}
                onChange={(e) => setValues(e.target.checked)}
              />
            </>
          }
          run={async (first, second) => {
            const r = await api.post(`${base}/datasets/compare`, {
              first,
              second,
              key: key || null,
              show_values: values,
            });
            return (
              <dl className="grid grid-cols-[auto_1fr] gap-x-6 gap-y-1 text-sm">
                {(
                  [
                    ["Rows", `${r.rows[0]} and ${r.rows[1]}`],
                    ["Rows added", r.rows_added],
                    ["Rows removed", r.rows_removed],
                    ["Rows changed", r.rows_changed],
                    ["Columns added", r.columns_added],
                    ["Columns removed", r.columns_removed],
                    ["Changed cells", r.cells_changed_by_column],
                    [
                      "Changed values",
                      r.cells
                        ?.map((c: any) => `row ${c.row}, ${c.column}: ${show(c.from)} to ${show(c.to)}`)
                        .join("; "),
                    ],
                  ] as [string, any][]
                )
                  .filter(
                    ([, v]) =>
                      v !== undefined &&
                      !(Array.isArray(v) && !v.length) &&
                      !(v && typeof v === "object" && !Object.keys(v).length),
                  )
                  .map(([k, v]) => (
                    <div key={k} className="contents">
                      <dt className="text-muted-foreground">{k}</dt>
                      <dd>{show(v)}</dd>
                    </div>
                  ))}
              </dl>
            );
          }}
        />
      </Modal>
    </Card>
  );
}
