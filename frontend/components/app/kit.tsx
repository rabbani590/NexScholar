"use client";
import Link from "next/link";
import { useEffect, useId, useRef, useState } from "react";
import {
  AlertTriangle,
  CheckCircle2,
  ChevronLeft,
  ChevronRight,
  Inbox,
  Info,
  Loader2,
  X,
  type LucideIcon,
} from "lucide-react";
import { buttonVariants } from "@/components/ui/button";
import { badgeVariants } from "@/components/ui/badge";
import { fieldClasses } from "@/components/ui/input";
import { cn as cx } from "@/lib/utils";
import { site } from "@/lib/site";
import { ApiError } from "./client";

const focus = "outline-none focus-visible:ring-[3px] focus-visible:ring-ring/60";

type Variant = "primary" | "outline" | "ghost" | "danger" | "destructive" | "gold";
function buttonClass(variant: Variant = "primary", size: "sm" | "md" = "md") {
  const v = variant === "primary" ? "default" : variant === "danger" ? "ghost" : variant;
  return cx(
    buttonVariants({ variant: v, size: size === "sm" ? "sm" : "default" }),
    variant === "danger" && "text-destructive-text hover:bg-destructive/10 hover:text-destructive-text",
  );
}
export function Button({
  variant,
  size,
  pending,
  icon: Icon,
  className,
  children,
  ...p
}: React.ButtonHTMLAttributes<HTMLButtonElement> & {
  variant?: Variant;
  size?: "sm" | "md";
  pending?: boolean;
  icon?: LucideIcon;
}) {
  return (
    <button
      type="button"
      {...p}
      disabled={p.disabled || pending}
      aria-busy={pending || undefined}
      className={cx(buttonClass(variant, size), className)}
    >
      {pending ? (
        <Loader2 className="size-4 animate-spin" aria-hidden />
      ) : Icon ? (
        <Icon className="size-4" aria-hidden />
      ) : null}
      {children}
    </button>
  );
}
export function LinkButton({
  href,
  variant,
  size,
  icon: Icon,
  className,
  children,
}: {
  href: string;
  variant?: Variant;
  size?: "sm" | "md";
  icon?: LucideIcon;
  className?: string;
  children: React.ReactNode;
}) {
  return (
    <Link href={href} className={cx(buttonClass(variant, size), className)}>
      {Icon && <Icon className="size-4" aria-hidden />}
      {children}
    </Link>
  );
}
export function IconButton({
  label,
  icon: Icon,
  className,
  ...p
}: React.ButtonHTMLAttributes<HTMLButtonElement> & { label: string; icon: LucideIcon }) {
  return (
    <button
      type="button"
      {...p}
      aria-label={label}
      title={label}
      className={cx(
        "inline-flex size-9 shrink-0 items-center justify-center rounded-lg text-muted-foreground transition hover:bg-muted hover:text-foreground disabled:opacity-50",
        focus,
        className,
      )}
    >
      <Icon className="size-4" aria-hidden />
    </button>
  );
}

/** The browser tab and the history name the page. The layout's own title is only there until it opens. */
export function usePageTitle(title?: string) {
  useEffect(() => {
    if (title) document.title = `${title} | ${site.name}`;
  }, [title]);
}

export function PageHeader({
  title,
  tab,
  description,
  actions,
  back,
}: {
  title: React.ReactNode;
  /** What the browser tab says, where the title on the page is not a name for it. */
  tab?: string;
  description?: React.ReactNode;
  actions?: React.ReactNode;
  back?: { href: string; label: string };
}) {
  usePageTitle(tab ?? (typeof title === "string" ? (back ? `${title}, ${back.label}` : title) : undefined));
  return (
    <header className="mb-6">
      {back && (
        <Link
          href={back.href}
          className="mb-2 inline-flex items-center gap-1 text-sm text-muted-foreground hover:text-foreground"
        >
          <ChevronLeft className="size-4" aria-hidden />
          {back.label}
        </Link>
      )}
      <div className="flex flex-wrap items-start justify-between gap-4">
        <div className="min-w-0 max-w-3xl">
          <h1 className="font-heading text-2xl font-bold tracking-tight text-foreground sm:text-3xl">{title}</h1>
          {description && <p className="mt-1.5 text-sm leading-relaxed text-muted-foreground">{description}</p>}
        </div>
        {actions && <div className="flex flex-wrap gap-2">{actions}</div>}
      </div>
    </header>
  );
}

export function Card({
  title,
  description,
  actions,
  className,
  children,
  flush,
}: {
  title?: React.ReactNode;
  description?: React.ReactNode;
  actions?: React.ReactNode;
  className?: string;
  children?: React.ReactNode;
  flush?: boolean;
}) {
  return (
    <section
      data-flush={flush || undefined}
      className={cx("min-w-0 rounded-lg border border-border bg-card text-card-foreground shadow-card", className)}
    >
      {(title || actions) && (
        <div className="flex flex-wrap items-start justify-between gap-3 px-5 pt-5">
          <div>
            <h2 className="font-heading text-base font-bold">{title}</h2>
            {description && <p className="mt-0.5 text-sm text-muted-foreground">{description}</p>}
          </div>
          {actions && <div className="flex gap-2">{actions}</div>}
        </div>
      )}
      <div className={flush ? "pt-4" : "p-5"}>{children}</div>
    </section>
  );
}

const control = fieldClasses;
export const Input = (p: React.InputHTMLAttributes<HTMLInputElement>) => (
  <input {...p} className={cx(control, "h-10", p.className)} />
);
export const Textarea = (p: React.TextareaHTMLAttributes<HTMLTextAreaElement>) => (
  <textarea rows={4} {...p} className={cx(control, "py-2 leading-relaxed", p.className)} />
);
export function Select({
  options,
  placeholder,
  ...p
}: React.SelectHTMLAttributes<HTMLSelectElement> & {
  options: (string | { value: string; label: string })[];
  placeholder?: string;
}) {
  return (
    <select {...p} className={cx(control, "h-10", p.className)}>
      {placeholder !== undefined && <option value="">{placeholder}</option>}
      {options.map((o) => {
        const v = typeof o === "string" ? { value: o, label: o } : o;
        return (
          <option key={v.value} value={v.value}>
            {v.label}
          </option>
        );
      })}
    </select>
  );
}
export function Field({
  label,
  hint,
  children,
  className,
}: {
  label: string;
  hint?: React.ReactNode;
  children: React.ReactNode;
  className?: string;
}) {
  return (
    <label className={cx("block", className)}>
      <span className="mb-1.5 block text-sm font-medium">{label}</span>
      {children}
      {hint && <span className="mt-1 block text-xs text-muted-foreground">{hint}</span>}
    </label>
  );
}
export function Check({ label, ...p }: React.InputHTMLAttributes<HTMLInputElement> & { label: React.ReactNode }) {
  return (
    <label className="flex items-start gap-2.5 text-sm">
      <input type="checkbox" {...p} className="mt-0.5 size-4 shrink-0 accent-primary" />
      <span>{label}</span>
    </label>
  );
}

type Tone = "neutral" | "good" | "warn" | "bad" | "gold" | "info";
const tones: Record<Tone, string> = {
  neutral: "bg-muted text-muted-foreground",
  good: "bg-success/10 text-success-text",
  warn: "bg-warning/10 text-warning-text",
  bad: "bg-destructive/10 text-destructive-text",
  gold: "bg-gold/15 text-gold-text",
  info: "bg-accent text-accent-foreground",
};
const badgeOf = {
  neutral: "secondary",
  good: "success",
  warn: "warning",
  bad: "destructive",
  gold: "gold",
  info: "secondary",
} as const;
export const Badge = ({ tone = "neutral", children }: { tone?: Tone; children: React.ReactNode }) => (
  <span className={badgeVariants({ variant: badgeOf[tone] })}>{children}</span>
);
function statusTone(s?: string | null): Tone {
  const v = (s ?? "").toLowerCase();
  if (/^(active|completed?|done|ready|approved|paid|captured|verified|resolved|enabled|accepted)$/.test(v))
    return "good";
  if (
    /^(pending|processing|queued|in_progress|draft|trialing|past_due|revision|revision_requested|revisions_requested|created|in_review|invited)$/.test(
      v,
    )
  )
    return "warn";
  if (/^(failed|error|cancelled|canceled|expired|rejected|revoked|disabled|suspended|overdue)$/.test(v)) return "bad";
  return "neutral";
}
export const Status = ({ value }: { value?: string | null }) =>
  value ? (
    <Badge tone={statusTone(value)}>{value.replace(/_/g, " ").replace(/^./, (c) => c.toUpperCase())}</Badge>
  ) : null;

export function Notice({
  tone = "info",
  title,
  children,
  action,
}: {
  tone?: "info" | "warn" | "bad" | "good";
  title?: string;
  children?: React.ReactNode;
  action?: React.ReactNode;
}) {
  const Icon = tone === "good" ? CheckCircle2 : tone === "info" ? Info : AlertTriangle;
  return (
    <div
      role={tone === "bad" ? "alert" : "status"}
      className={cx("flex items-start gap-3 rounded-lg px-4 py-3 text-sm", tones[tone])}
    >
      <Icon className="mt-0.5 size-4 shrink-0" aria-hidden />
      <div className="min-w-0 flex-1 break-words">
        {title && <p className="font-semibold">{title}</p>}
        {children}
      </div>
      {action}
    </div>
  );
}
export function ErrorNote({ error, retry }: { error: ApiError | null | undefined; retry?: () => void }) {
  if (!error) return null;
  if (error.code === "subscription_required")
    return (
      <Notice
        tone="warn"
        title="Premium subscription needed"
        action={
          <LinkButton href="/subscription" size="sm">
            View plans
          </LinkButton>
        }
      >
        {error.message}
      </Notice>
    );
  if (/not_configured|unconfigured/.test(error.code))
    return (
      <Notice tone="warn" title="Not configured">
        {error.message}
      </Notice>
    );
  return (
    <Notice
      tone="bad"
      action={
        retry && (
          <Button size="sm" variant="outline" onClick={retry}>
            Try again
          </Button>
        )
      }
    >
      {error.message}
      {typeof (error.details as { hint?: unknown } | null)?.hint === "string" && (
        <span className="mt-1 block">{(error.details as { hint: string }).hint}</span>
      )}
    </Notice>
  );
}
export function Empty({
  icon: Icon = Inbox,
  title,
  children,
  action,
}: {
  icon?: LucideIcon;
  title: string;
  children?: React.ReactNode;
  action?: React.ReactNode;
}) {
  return (
    <div className="flex flex-col items-center px-6 py-12 text-center">
      <Icon className="mb-3 size-7 text-muted-foreground" strokeWidth={1.5} aria-hidden />
      <p className="font-medium">{title}</p>
      {children && <p className="mt-1 max-w-md text-sm text-muted-foreground">{children}</p>}
      {action && <div className="mt-4">{action}</div>}
    </div>
  );
}
export const Skeleton = ({ rows = 3, className }: { rows?: number; className?: string }) => (
  <div className={cx("space-y-3", className)} role="status" aria-label="Loading">
    {Array.from({ length: rows }, (_, i) => (
      <div key={i} className="h-10 animate-pulse rounded-lg bg-skeleton" />
    ))}
  </div>
);

/** Holds a message or placeholder off the edge of a card whose content runs to the edge. */
const Inset = ({ children }: { children: React.ReactNode }) => (
  <div className="in-data-flush:px-5 in-data-flush:pb-5">{children}</div>
);
/**
 * Loading, error and empty handling around a fetched value. `page` is for a value that the whole page
 * needs: the way back and a heading are then there from the start, and stay when the request fails.
 */
export function Load<T>({
  q,
  children,
  rows,
  empty,
  page,
}: {
  q: { data: T | undefined; error: ApiError | null; loading: boolean; reload: () => void };
  children: (d: T) => React.ReactNode;
  rows?: number;
  empty?: React.ReactNode;
  page?: { href?: string; label: string };
}) {
  const back = page?.href ? { href: page.href, label: page.label } : undefined;
  if (q.data === undefined) {
    if (q.error) {
      const gone = q.error.status === 404;
      return (
        <>
          {page && <PageHeader back={back} title={gone ? "Not found" : "This page could not be opened"} />}
          <Inset>
            {gone && page ? (
              <Notice
                action={
                  back && (
                    <LinkButton href={back.href} size="sm" variant="outline">
                      Go back
                    </LinkButton>
                  )
                }
              >
                It may have been deleted, or it is not shared with you.
              </Notice>
            ) : (
              <ErrorNote error={q.error} retry={gone ? undefined : q.reload} />
            )}
          </Inset>
        </>
      );
    }
    return q.loading ? (
      <>
        {page && <PageHeader back={back} title="Loading…" />}
        <Inset>
          <Skeleton rows={rows} />
        </Inset>
      </>
    ) : null;
  }
  const list = Array.isArray(q.data) ? q.data : (q.data as { items?: unknown } | null)?.items;
  return (
    <>
      {q.error && (
        <div className="mb-4">
          <Inset>
            <Notice
              tone="warn"
              title="This may be out of date"
              action={
                <Button size="sm" variant="outline" onClick={q.reload}>
                  Try again
                </Button>
              }
            >
              {q.error.message}
            </Notice>
          </Inset>
        </div>
      )}
      {empty && Array.isArray(list) && !list.length ? empty : children(q.data)}
    </>
  );
}

/** A column without render shows a field of the row, so its key must be one. */
export type Column<T> = { label: string; align?: "right"; className?: string } & (
  { key: string; render: (row: T) => React.ReactNode } | { key: Extract<keyof T, string>; render?: undefined }
);
export function Table<T extends object>({
  columns,
  rows,
  rowKey,
  caption,
}: {
  columns: Column<T>[];
  rows: T[];
  rowKey?: (r: T, i: number) => string;
  caption?: string;
}) {
  return (
    <div className="relative overflow-x-auto" tabIndex={0} role="region" aria-label={caption ?? "Table"}>
      <table className="w-full border-collapse text-sm">
        {caption && <caption className="sr-only">{caption}</caption>}
        <thead>
          <tr className="border-y border-border bg-muted/50 text-left">
            {columns.map((c) => (
              <th
                key={c.key}
                scope="col"
                className={cx(
                  "px-5 py-2.5 text-xs font-medium whitespace-nowrap text-muted-foreground",
                  c.align === "right" && "text-right",
                )}
              >
                {c.label || <span className="sr-only">Actions</span>}
              </th>
            ))}
          </tr>
        </thead>
        <tbody>
          {rows.map((r, i) => (
            <tr
              key={rowKey ? rowKey(r, i) : "id" in r ? String(r.id) : i}
              className="border-b border-border last:border-0 hover:bg-muted/40"
            >
              {columns.map((c) => (
                <td
                  key={c.key}
                  className={cx("px-5 py-3 align-top", c.align === "right" && "text-right tabular-nums", c.className)}
                >
                  {c.render ? c.render(r) : show(r[c.key as keyof T])}
                </td>
              ))}
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}
export function show(v: unknown): React.ReactNode {
  if (v === null || v === undefined || v === "") return "—";
  if (typeof v === "boolean") return v ? "Yes" : "No";
  if (typeof v === "number")
    return Number.isInteger(v)
      ? v.toLocaleString()
      : Math.abs(v) < 0.001 && v !== 0
        ? v.toExponential(2)
        : v.toLocaleString(undefined, { maximumFractionDigits: 4 });
  if (Array.isArray(v)) return v.every((x) => typeof x !== "object") ? v.join(", ") : `${v.length} entries`;
  if (typeof v === "object")
    return Object.entries(v as object)
      .map(([k, x]) => `${k}: ${typeof x === "object" ? JSON.stringify(x) : x}`)
      .join("; ");
  return String(v);
}
export function Pager({
  total,
  limit,
  offset,
  onChange,
}: {
  total: number;
  limit: number;
  offset: number;
  onChange: (o: number) => void;
}) {
  if (total <= limit) return null;
  return (
    <div className="flex items-center justify-between gap-3 px-5 py-3 text-sm text-muted-foreground">
      <span>
        {offset + 1} to {Math.min(offset + limit, total)} of {total.toLocaleString()}
      </span>
      <span className="flex gap-1">
        <IconButton
          label="Previous page"
          icon={ChevronLeft}
          disabled={!offset}
          onClick={() => onChange(Math.max(0, offset - limit))}
        />
        <IconButton
          label="Next page"
          icon={ChevronRight}
          disabled={offset + limit >= total}
          onClick={() => onChange(offset + limit)}
        />
      </span>
    </div>
  );
}

export function Tabs({
  tabs,
  value,
  onChange,
}: {
  tabs: { id: string; label: string }[];
  value: string;
  onChange: (id: string) => void;
}) {
  const move = (e: React.KeyboardEvent, i: number) => {
    const last = tabs.length - 1;
    const to: Record<string, number> = { ArrowRight: i + 1, ArrowLeft: i - 1, Home: 0, End: last };
    if (!(e.key in to)) return;
    e.preventDefault();
    const n = (to[e.key] + tabs.length) % tabs.length;
    onChange(tabs[n].id);
    ((e.currentTarget.parentElement as HTMLElement).children[n] as HTMLElement).focus();
  };
  return (
    <div role="tablist" className="mb-6 flex gap-1 overflow-x-auto border-b border-border">
      {tabs.map((t, i) => (
        <button
          key={t.id}
          role="tab"
          type="button"
          aria-selected={value === t.id}
          tabIndex={value === t.id ? 0 : -1}
          onKeyDown={(e) => move(e, i)}
          onClick={() => onChange(t.id)}
          className={cx(
            "-mb-px border-b-2 px-3 py-2.5 text-sm font-medium whitespace-nowrap outline-none focus-visible:bg-muted",
            value === t.id
              ? "border-primary text-foreground"
              : "border-transparent text-muted-foreground hover:text-foreground",
          )}
        >
          {t.label}
        </button>
      ))}
    </div>
  );
}

export function Modal({
  open,
  onClose,
  title,
  children,
  wide,
}: {
  open: boolean;
  onClose: () => void;
  title: string;
  children: React.ReactNode;
  wide?: boolean;
}) {
  const ref = useRef<HTMLDialogElement>(null);
  const id = useId();
  useEffect(() => {
    const d = ref.current;
    if (!d) return;
    if (open && !d.open) {
      d.showModal();
      // The browser starts on the Close button. Start where the work is: the first field, or else the
      // first button of the body, which in a confirmation is the safe one.
      const body = d.querySelector("[data-modal-body]");
      const first =
        body?.querySelector<HTMLElement>("[autofocus], input:not([type=hidden], :disabled), select, textarea") ??
        body?.querySelector<HTMLElement>("button:not(:disabled), a[href]");
      first?.focus({ preventScroll: true });
    }
    if (!open && d.open) d.close();
  }, [open]);
  return (
    <dialog
      ref={ref}
      aria-labelledby={id}
      onCancel={(e) => {
        e.preventDefault();
        onClose();
      }}
      onMouseDown={(e) => e.target === ref.current && onClose()}
      className={cx(
        "m-auto max-h-[90dvh] w-[calc(100%-2rem)] overflow-y-auto rounded-lg border border-border bg-card p-0 text-card-foreground shadow-overlay backdrop:bg-overlay",
        wide ? "max-w-3xl" : "max-w-lg",
      )}
    >
      {open && (
        <div className="p-6">
          <div className="mb-5 flex items-center justify-between gap-3">
            <h2 id={id} className="font-heading text-xl font-bold">
              {title}
            </h2>
            <IconButton label="Close" icon={X} onClick={onClose} />
          </div>
          <div data-modal-body>{children}</div>
        </div>
      )}
    </dialog>
  );
}
export function Confirm({
  label,
  title,
  body,
  onConfirm,
  variant = "danger",
  size = "sm",
  icon,
  confirmLabel,
  iconOnly,
}: {
  label: string;
  title: string;
  body: React.ReactNode;
  onConfirm: () => Promise<unknown>;
  variant?: Variant;
  size?: "sm" | "md";
  icon?: LucideIcon;
  confirmLabel?: string;
  iconOnly?: boolean;
}) {
  const [open, setOpen] = useState(false);
  const [pending, setPending] = useState(false);
  const [error, setError] = useState<ApiError | null>(null);
  const go = async () => {
    setPending(true);
    setError(null);
    try {
      await onConfirm();
      setOpen(false);
    } catch (e) {
      setError(e as ApiError);
    } finally {
      setPending(false);
    }
  };
  return (
    <>
      {iconOnly && icon ? (
        <IconButton label={label} icon={icon} onClick={() => setOpen(true)} />
      ) : (
        <Button variant={variant} size={size} icon={icon} onClick={() => setOpen(true)}>
          {label}
        </Button>
      )}
      <Modal open={open} onClose={() => setOpen(false)} title={title}>
        <div className="text-sm leading-relaxed text-muted-foreground">{body}</div>
        <div className="mt-4">
          <ErrorNote error={error} />
        </div>
        <div className="mt-6 flex justify-end gap-2">
          <Button variant="outline" onClick={() => setOpen(false)}>
            Keep it
          </Button>
          <Button variant={variant === "danger" ? "destructive" : variant} pending={pending} onClick={go}>
            {confirmLabel ?? label}
          </Button>
        </div>
      </Modal>
    </>
  );
}

export const Stat = ({ label, value, hint }: { label: string; value: React.ReactNode; hint?: React.ReactNode }) => (
  <div className="rounded-lg border border-border bg-card p-4 sm:p-5 shadow-card">
    <p className="text-sm text-muted-foreground">{label}</p>
    <p className="mt-1.5 text-2xl font-semibold tracking-tight">{value}</p>
    {hint && <div className="mt-1 text-xs text-muted-foreground">{hint}</div>}
  </div>
);
/** `score` is for values where more is better, so a full bar is no warning. */
export function Meter({ value, max, label, score }: { value: number; max: number; label: string; score?: boolean }) {
  const pct = max > 0 ? Math.min(100, (value / max) * 100) : 0;
  return (
    <div
      role="meter"
      aria-label={label}
      aria-valuenow={value}
      aria-valuemin={0}
      aria-valuemax={max}
      className="h-2 overflow-hidden rounded-full bg-secondary"
    >
      <div
        className={cx("h-full rounded-full", pct >= 90 && !score ? "bg-destructive" : "bg-primary")}
        style={{ width: `${pct}%` }}
      />
    </div>
  );
}

/** Horizontal bars for one measure. The value is always printed, so colour carries nothing alone. */
export function Bars({
  data,
  format = (n) => n.toLocaleString(),
  empty = "No data yet.",
}: {
  data: { label: string; value: number }[];
  format?: (n: number) => string;
  empty?: string;
}) {
  if (!data.length) return <p className="text-sm text-muted-foreground">{empty}</p>;
  const max = Math.max(...data.map((d) => Math.abs(d.value)), 1e-12);
  return (
    <ul className="space-y-2.5">
      {data.map((d) => (
        <li
          key={d.label}
          className="group grid grid-cols-[minmax(0,9rem)_1fr_auto] items-center gap-3 text-sm"
          title={`${d.label}: ${format(d.value)}`}
        >
          <span className="truncate text-muted-foreground">{d.label}</span>
          <span className="h-3">
            <span
              className="block h-full rounded-r-[4px] bg-chart-1 group-hover:brightness-110"
              style={{ width: `${(Math.abs(d.value) / max) * 100}%`, minWidth: d.value ? 2 : 0 }}
            />
          </span>
          <span className="tabular-nums">{format(d.value)}</span>
        </li>
      ))}
    </ul>
  );
}
/** Vertical columns over time for one measure, with a hover and focus readout. */
export function Columns({
  data,
  format = (n) => n.toLocaleString(),
  label,
}: {
  data: { label: string; value: number }[];
  format?: (n: number) => string;
  label: string;
}) {
  const [on, setOn] = useState<number | null>(null);
  if (!data.length) return <p className="text-sm text-muted-foreground">No data yet.</p>;
  const max = Math.max(...data.map((d) => d.value), 1e-12);
  const cur = on === null ? null : data[on];
  return (
    <figure aria-label={label}>
      <p className="mb-2 h-5 text-sm text-muted-foreground" aria-live="polite">
        {cur ? (
          <>
            {cur.label}: <strong className="text-foreground">{format(cur.value)}</strong>
          </>
        ) : (
          `Highest: ${format(max)}`
        )}
      </p>
      <div className="flex h-36 items-end gap-0.5 border-b border-border" onMouseLeave={() => setOn(null)}>
        {data.map((d, i) => (
          <button
            type="button"
            key={d.label + i}
            aria-label={`${d.label}: ${format(d.value)}`}
            onMouseEnter={() => setOn(i)}
            onFocus={() => setOn(i)}
            className="flex h-full min-w-0 flex-1 items-end justify-center outline-none"
          >
            <span
              className={cx("block w-full max-w-6 rounded-t-[4px] bg-chart-1", on !== null && on !== i && "opacity-50")}
              style={{ height: `${(d.value / max) * 100}%`, minHeight: d.value ? 2 : 0 }}
            />
          </button>
        ))}
      </div>
      <figcaption className="mt-1.5 flex justify-between text-xs text-muted-foreground">
        <span>{data[0].label}</span>
        {data.length > 1 && <span>{data[data.length - 1].label}</span>}
      </figcaption>
    </figure>
  );
}
