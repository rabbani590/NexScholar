"use client";
import type { Shape } from "@/lib/routes";
import { useState } from "react";
import { Plus } from "lucide-react";
import { api, ApiError } from "@/components/app/client";
import {
  Badge,
  Button,
  Confirm,
  ErrorNote,
  LinkButton,
  Modal,
  Notice,
  PageHeader,
  Status,
  Tabs,
} from "@/components/app/kit";
import { Integrations } from "@/components/app/integrations";
import { RoleGate } from "@/components/app/shell";
import { useMe } from "@/components/app/session";
import { date, dateTime, label, minor, num } from "@/components/app/format";
import { Limits, Models, Skills } from "./parts/ai";
import { Features } from "./parts/features";
import { NewInstitution, InstitutionPanel } from "./parts/institutions";
import { Metrics } from "./parts/metrics";
import { Payments } from "./parts/payments";
import { Plans } from "./parts/plans";
import { ROLES, Listing } from "./parts/shared";
import { UserPanel } from "./parts/users";

const TABS = [
  "overview",
  "users",
  "subscriptions",
  "payments",
  "institutions",
  "plans",
  "limits",
  "models",
  "skills",
  "features",
  "audit",
].map((id) => ({
  id,
  label: ({ limits: "AI limits", audit: "Audit log" } as Record<string, string>)[id] ?? label(id),
}));
export default function Admin() {
  const { me } = useMe();
  const [tab, setTab] = useState("overview"),
    [user, setUser] = useState<Shape<"UserRow"> | null>(null),
    [inst, setInst] = useState<Shape<"InstitutionOut"> | null>(null),
    [make, setMake] = useState(false),
    [tick, setTick] = useState(0),
    [err, setErr] = useState<ApiError | null>(null);
  const bump = () => setTick((t) => t + 1);
  if (me.role === "admin" && !me.mfa_enabled)
    return (
      <>
        <PageHeader title="Administration" />
        <Notice
          tone="warn"
          title="Turn on two-step sign-in"
          action={
            <LinkButton href="/account" size="sm">
              Set up
            </LinkButton>
          }
        >
          Administrators need two-step sign-in before they can open this area.
        </Notice>
      </>
    );
  return (
    <RoleGate me={me} roles={["admin"]}>
      <PageHeader
        title="Administration"
        description="Accounts, revenue and AI spending. Research content is never shown here."
      />
      <Tabs
        tabs={me.is_super_admin ? [...TABS, { id: "integrations", label: "Integrations" }] : TABS}
        value={tab}
        onChange={setTab}
      />
      <ErrorNote error={err} />
      {tab === "overview" && <Metrics />}
      {tab === "users" && (
        <Listing
          key="u"
          path="/admin/users"
          title="Users"
          search="Search name or email"
          filter={{ name: "role", label: "All roles", options: ROLES.map((r) => r.value) }}
          tick={tick}
          columns={() => [
            {
              key: "email",
              label: "User",
              render: (u) => (
                <>
                  <span className="font-medium">{u.name}</span>
                  <span className="block text-muted-foreground">{u.email}</span>
                </>
              ),
            },
            { key: "role", label: "Role", render: (u) => label(u.role) },
            {
              key: "is_active",
              label: "Account",
              render: (u) => <Badge tone={u.is_active ? "good" : "bad"}>{u.is_active ? "Active" : "Suspended"}</Badge>,
            },
            { key: "mfa_enabled", label: "Two-step" },
            { key: "created_at", label: "Joined", render: (u) => date(u.created_at) },
            {
              key: "x",
              label: "",
              render: (u) => (
                <Button size="sm" variant="outline" onClick={() => setUser(u)}>
                  Manage
                </Button>
              ),
            },
          ]}
        />
      )}
      {tab === "subscriptions" && (
        <Listing
          key="s"
          path="/admin/subscriptions"
          title="Subscriptions"
          search="Search customer"
          filter={{
            name: "status",
            label: "Any status",
            options: ["active", "past_due", "pending", "cancelled", "expired"],
          }}
          columns={(reload) => [
            { key: "c", label: "Customer", render: (s) => s.user_email ?? s.institution_name ?? "Deleted account" },
            { key: "plan_code", label: "Plan", render: (s) => label(s.plan_code) },
            {
              key: "a",
              label: "Price",
              align: "right",
              render: (s) => `${minor(s.unit_amount_minor, s.currency)}${s.seats > 1 ? ` × ${num(s.seats)}` : ""}`,
            },
            {
              key: "status",
              label: "Status",
              render: (s) => (
                <span className="flex flex-wrap gap-1">
                  <Status value={s.status} />
                  {s.cancel_at_period_end && <Badge>Ending</Badge>}
                </span>
              ),
            },
            { key: "provider", label: "Provider", render: (s) => label(s.provider) },
            { key: "end", label: "Period ends", render: (s) => date(s.current_period_end) },
            {
              key: "x",
              label: "",
              render: (s) => (
                <span className="flex justify-end gap-2">
                  {s.provider !== "contract" && (
                    <Button
                      size="sm"
                      variant="outline"
                      onClick={async () => {
                        setErr(null);
                        try {
                          await api.post(`/admin/subscriptions/${s.id}/sync`);
                          reload();
                        } catch (e) {
                          setErr(e as ApiError);
                        }
                      }}
                    >
                      Refresh
                    </Button>
                  )}
                  {["active", "past_due"].includes(s.status) && !s.cancel_at_period_end && (
                    <Confirm
                      label="Cancel"
                      title="Cancel this subscription?"
                      body="It is not renewed. Access continues to the end of the paid period."
                      confirmLabel="Cancel subscription"
                      onConfirm={async () => {
                        await api.post(`/admin/subscriptions/${s.id}/cancel`, { at_period_end: true });
                        reload();
                      }}
                    />
                  )}
                </span>
              ),
            },
          ]}
        />
      )}
      {tab === "payments" && <Payments />}
      {tab === "institutions" && (
        <Listing
          key="i"
          path="/admin/institutions"
          title="Institutions"
          search="Search institutions"
          tick={tick}
          actions={
            <Button size="sm" icon={Plus} onClick={() => setMake(true)}>
              New institution
            </Button>
          }
          columns={() => [
            {
              key: "name",
              label: "Name",
              render: (i) => (
                <>
                  <span className="font-medium">{i.name}</span>
                  <span className="block text-muted-foreground">{i.country}</span>
                </>
              ),
            },
            { key: "billing_email", label: "Billing email" },
            { key: "seats", label: "Seats", align: "right", render: (i) => `${num(i.seats_used)} of ${num(i.seats)}` },
            {
              key: "active",
              label: "Status",
              render: (i) => <Badge tone={i.active ? "good" : "neutral"}>{i.active ? "Active" : "Inactive"}</Badge>,
            },
            {
              key: "x",
              label: "",
              render: (i) => (
                <Button size="sm" variant="outline" onClick={() => setInst(i)}>
                  Manage
                </Button>
              ),
            },
          ]}
        />
      )}
      {tab === "plans" && <Plans />}
      {tab === "limits" && <Limits />}
      {tab === "models" && <Models />}
      {tab === "skills" && <Skills />}
      {tab === "features" && <Features />}
      {tab === "integrations" && me.is_super_admin && <Integrations />}
      {tab === "audit" && (
        <Listing
          key="a"
          path="/admin/audit"
          title="Audit log"
          columns={() => [
            { key: "created_at", label: "When", render: (a) => dateTime(a.created_at) },
            { key: "actor", label: "Who", render: (a) => a.actor_email ?? a.actor_id ?? "System" },
            { key: "action", label: "Action", render: (a) => label(a.action.replace(/\./g, " ")) },
            { key: "target", label: "Target", className: "max-w-48 break-all" },
            {
              key: "meta",
              label: "Details",
              className: "max-w-md break-words text-muted-foreground",
              render: (a) =>
                Object.entries(a.meta)
                  .map(([k, v]) => `${label(k)}: ${typeof v === "object" ? JSON.stringify(v) : v}`)
                  .join("; "),
            },
          ]}
        />
      )}
      <Modal wide open={!!user} onClose={() => setUser(null)} title={user?.name ?? "User"}>
        {user && <UserPanel id={user.id} onChange={bump} />}
      </Modal>
      <Modal open={make} onClose={() => setMake(false)} title="New institution">
        <NewInstitution
          onDone={() => {
            setMake(false);
            bump();
          }}
        />
      </Modal>
      <Modal wide open={!!inst} onClose={() => setInst(null)} title={inst?.name ?? "Institution"}>
        {inst && <InstitutionPanel inst={inst} onChange={bump} />}
      </Modal>
    </RoleGate>
  );
}
