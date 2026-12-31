"use client";
import { useEffect, useState } from "react";
import { type AnswerOf, ApiError, items, qs, type Shape, useApi } from "@/components/app/client";
import { Button, Card, Empty, ErrorNote, Input, Load, Pager, Select, Table, type Column } from "@/components/app/kit";
import { label, minor } from "@/components/app/format";

export const PROVIDERS = ["cashfree", "razorpay", "stripe"] as const;
export const ROLES = ["researcher", "supervisor", "institution_admin", "admin"].map((v) => ({
  value: v,
  label: label(v),
}));
export const sums = (l: Shape<"Money">[]) =>
  l.length ? l.map((m) => minor(m.amount_minor, m.currency)).join(" + ") : "None";
export const iso = (d: string, end = false) => new Date(`${d}T${end ? "23:59:59" : "00:00:00"}`).toISOString();

/** Paged admin table with optional search and filter. */
type Lists =
  | "/admin/users"
  | "/admin/subscriptions"
  | "/admin/institutions"
  | "/admin/audit"
  | "/admin/payments"
  | "/admin/refunds";
type RowOf<P extends Lists> = AnswerOf<P>["items"][number];
export function Listing<const P extends Lists>({
  path,
  title,
  columns,
  search,
  filter,
  actions,
  tick,
}: {
  path: P;
  title: string;
  columns: (reload: () => void) => Column<RowOf<P>>[];
  search?: string;
  filter?: { name: string; label: string; options: string[] };
  actions?: React.ReactNode;
  tick?: number;
}) {
  const [t, setT] = useState(""),
    [s, setS] = useState(""),
    [f, setF] = useState(""),
    [offset, setOffset] = useState(0);
  useEffect(() => {
    const x = setTimeout(() => {
      setS(t);
      setOffset(0);
    }, 250);
    return () => clearTimeout(x);
  }, [t]);
  const q = useApi<Lists>(
    `${path as Lists}${qs({ q: s, ...(filter ? { [filter.name]: f } : {}), limit: 25, offset })}` as Lists,
  );
  const { reload } = q;
  useEffect(() => {
    if (tick) reload();
  }, [tick, reload]);
  return (
    <Card flush title={title} actions={actions}>
      {(search || filter) && (
        <div className="flex flex-wrap gap-3 px-5 pb-4">
          {search && (
            <Input
              aria-label={search}
              placeholder={search}
              className="max-w-sm"
              value={t}
              onChange={(e) => setT(e.target.value)}
            />
          )}
          {filter && (
            <Select
              aria-label={filter.label}
              className="w-48"
              placeholder={filter.label}
              options={filter.options.map((v) => ({ value: v, label: label(v) }))}
              value={f}
              onChange={(e) => {
                setF(e.target.value);
                setOffset(0);
              }}
            />
          )}
        </div>
      )}
      <Load q={q} rows={5} empty={<Empty title="Nothing to show" />}>
        {(d) => (
          <>
            <Table caption={title} rows={items(d) as RowOf<P>[]} columns={columns(reload)} />
            <Pager total={d.total ?? 0} limit={25} offset={offset} onChange={setOffset} />
          </>
        )}
      </Load>
    </Card>
  );
}

export const Form = ({
  go,
  children,
  button = "Save",
}: {
  go: { run: () => Promise<unknown>; pending: boolean; error: ApiError | null };
  children: React.ReactNode;
  button?: string;
}) => (
  <form
    className="space-y-4"
    onSubmit={(e) => {
      e.preventDefault();
      go.run();
    }}
  >
    {children}
    <ErrorNote error={go.error} />
    <div className="flex justify-end">
      <Button type="submit" pending={go.pending}>
        {button}
      </Button>
    </div>
  </form>
);
