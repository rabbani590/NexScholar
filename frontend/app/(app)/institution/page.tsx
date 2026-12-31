"use client";
import { useEffect, useState } from "react";
import { Building2, Plus } from "lucide-react";
import { type AnswerOf, api, type BodyOf, items, qs, type Shape, useAction, useApi } from "@/components/app/client";
import {
  Badge,
  Bars,
  Button,
  Card,
  Check,
  Confirm,
  Empty,
  ErrorNote,
  Field,
  Input,
  Load,
  Meter,
  Modal,
  PageHeader,
  Pager,
  Select,
  Stat,
  Status,
  Table,
  Tabs,
} from "@/components/app/kit";
import { Invitations } from "@/components/app/invitations";
import { useMe } from "@/components/app/session";
import { date, label, minor, money, num } from "@/components/app/format";

type Member = AnswerOf<`/institutions/${string}/members`>["items"][number];
type MemberIn = BodyOf<`/institutions/${string}/members`, "post">;
type MemberForm = { id?: string; email?: string; role: string; department_id: string; has_seat: boolean };

const ROLES = ["student", "faculty", "supervisor", "department_admin", "admin"].map((v) => ({
  value: v,
  label: v === "admin" ? "University administrator" : v === "department_admin" ? "Department administrator" : label(v),
}));

function Members({ id, onSeats }: { id: string; onSeats: () => void }) {
  const [t, setT] = useState(""),
    [f, setF] = useState({ q: "", role: "", department_id: "" }),
    [offset, setOffset] = useState(0);
  useEffect(() => {
    const x = setTimeout(() => {
      setF((o) => ({ ...o, q: t }));
      setOffset(0);
    }, 250);
    return () => clearTimeout(x);
  }, [t]);
  const q = useApi(`/institutions/${id}/members${qs({ ...f, limit: 25, offset })}`),
    deps = useApi(`/institutions/${id}/departments`);
  const depOpts = items(deps.data).map((d) => ({ value: d.id, label: d.name }));
  const done = () => {
    q.reload();
    onSeats();
  };
  const [form, setForm] = useState<MemberForm | null>(null);
  const save = useAction(async () => {
    if (!form) return;
    const b = {
      role: form.role as MemberIn["role"],
      department_id: form.department_id || null,
      has_seat: form.has_seat,
    };
    if (form.id) await api.patch(`/institutions/${id}/members/${form.id}`, b);
    else await api.post(`/institutions/${id}/members`, { ...b, email: form.email ?? "" });
    setForm(null);
    done();
  });
  const open = (m?: Member) => {
    save.setError(null);
    setForm(
      m
        ? { ...m, department_id: m.department_id ?? "" }
        : { email: "", role: "student", department_id: "", has_seat: true },
    );
  };
  return (
    <Card
      flush
      title="Members"
      actions={
        <Button size="sm" icon={Plus} onClick={() => open()}>
          Invite member
        </Button>
      }
    >
      <div className="grid gap-3 px-5 pb-4 sm:grid-cols-3">
        <Input
          aria-label="Search members"
          placeholder="Search name or email"
          value={t}
          onChange={(e) => setT(e.target.value)}
        />
        <Select
          aria-label="Role"
          placeholder="All roles"
          options={ROLES}
          value={f.role}
          onChange={(e) => {
            setF({ ...f, role: e.target.value });
            setOffset(0);
          }}
        />
        <Select
          aria-label="Department"
          placeholder="All departments"
          options={depOpts}
          value={f.department_id}
          onChange={(e) => {
            setF({ ...f, department_id: e.target.value });
            setOffset(0);
          }}
        />
      </div>
      <Load
        q={q}
        empty={
          <Empty title="No members found">
            Invite students, faculty and supervisors by email. They accept after signing in.
          </Empty>
        }
      >
        {(d) => (
          <>
            <Table
              caption="Members"
              rows={items(d)}
              columns={[
                {
                  key: "email",
                  label: "Person",
                  render: (m) => (
                    <>
                      <span className="font-medium">{m.name ?? m.email}</span>
                      {m.name && <span className="block text-muted-foreground">{m.email}</span>}
                    </>
                  ),
                },
                { key: "role", label: "Role", render: (m) => label(m.role) },
                {
                  key: "department_id",
                  label: "Department",
                  render: (m) => depOpts.find((x) => x.value === m.department_id)?.label ?? "—",
                },
                { key: "status", label: "Status", render: (m) => <Status value={m.status} /> },
                {
                  key: "has_seat",
                  label: "Premium",
                  render: (m) => (m.has_seat ? <Badge tone="gold">Seat</Badge> : "—"),
                },
                {
                  key: "x",
                  label: "",
                  render: (m) => (
                    <span className="flex justify-end gap-2">
                      <Button size="sm" variant="outline" onClick={() => open(m)}>
                        Edit
                      </Button>
                      <Confirm
                        label="Remove"
                        title="Remove this member?"
                        body="They lose any seat from your institution. Their own projects stay in their account."
                        onConfirm={async () => {
                          await api.del(`/institutions/${id}/members/${m.id}`);
                          done();
                        }}
                      />
                    </span>
                  ),
                },
              ]}
            />
            <Pager total={d.total} limit={25} offset={offset} onChange={setOffset} />
          </>
        )}
      </Load>
      <Modal open={!!form} onClose={() => setForm(null)} title={form?.id ? "Edit member" : "Invite member"}>
        {form && (
          <form
            className="space-y-4"
            onSubmit={(e) => {
              e.preventDefault();
              save.run();
            }}
          >
            <Field label="Email">
              <Input
                type="email"
                required
                disabled={!!form.id}
                value={form.email}
                onChange={(e) => setForm({ ...form, email: e.target.value })}
              />
            </Field>
            <Field label="Role">
              <Select options={ROLES} value={form.role} onChange={(e) => setForm({ ...form, role: e.target.value })} />
            </Field>
            <Field label="Department">
              <Select
                placeholder="None"
                options={depOpts}
                value={form.department_id}
                onChange={(e) => setForm({ ...form, department_id: e.target.value })}
              />
            </Field>
            <Check
              label="Give a Premium seat"
              checked={form.has_seat}
              onChange={(e) => setForm({ ...form, has_seat: e.target.checked })}
            />
            {!form.id && (
              <p className="text-sm text-muted-foreground">
                They get an email if this server can send mail. The invitation also appears when they sign in with this
                address.
              </p>
            )}
            <ErrorNote error={save.error} />
            <div className="flex justify-end">
              <Button type="submit" pending={save.pending}>
                {form.id ? "Save" : "Invite"}
              </Button>
            </div>
          </form>
        )}
      </Modal>
    </Card>
  );
}
function Departments({ id }: { id: string }) {
  const q = useApi(`/institutions/${id}/departments`),
    [name, setName] = useState("");
  const add = useAction(async () => {
    await api.post(`/institutions/${id}/departments`, { name });
    setName("");
    q.reload();
  });
  return (
    <Card title="Departments">
      <form
        className="mb-4 flex max-w-lg gap-2"
        onSubmit={(e) => {
          e.preventDefault();
          add.run();
        }}
      >
        <Input
          required
          aria-label="Department name"
          placeholder="Department name"
          value={name}
          onChange={(e) => setName(e.target.value)}
        />
        <Button type="submit" pending={add.pending}>
          Add
        </Button>
      </form>
      <ErrorNote error={add.error} />
      <Load q={q} empty={<p className="text-sm text-muted-foreground">No departments yet.</p>}>
        {(d) => (
          <ul className="divide-y divide-border">
            {items(d).map((x) => (
              <li key={x.id} className="flex items-center justify-between py-3">
                {x.name}
                <Confirm
                  label="Delete"
                  title={`Delete ${x.name}?`}
                  body="Its members stay in the institution without a department."
                  onConfirm={async () => {
                    await api.del(`/institutions/${id}/departments/${x.id}`);
                    q.reload();
                  }}
                />
              </li>
            ))}
          </ul>
        )}
      </Load>
    </Card>
  );
}
function Report({ id }: { id: string }) {
  const q = useApi(`/institutions/${id}/report`);
  return (
    <Load q={q}>
      {(r) => {
        const ai = r.ai_usage_this_month;
        return (
          <div className="space-y-6">
            <p className="text-sm text-muted-foreground">
              Totals only. What members research, write and upload stays private to them.
            </p>
            <div className="grid grid-cols-2 gap-3 sm:gap-4 sm:grid-cols-2 lg:grid-cols-4">
              <Stat label="Active members" value={num(r.members.active)} hint={`${num(r.members.invited)} invited`} />
              <Stat label="AI requests this month" value={ai ? num(ai.requests) : "Not available"} />
              <Stat label="AI cost this month" value={ai ? money(ai.cost_usd) : "Not available"} />
            </div>
            <div className="grid gap-6 lg:grid-cols-2">
              <Card title="Members by role">
                <Bars
                  data={Object.entries(r.members.by_role).map(([k, v]) => ({ label: label(k), value: v as number }))}
                />
              </Card>
              <Card title="Members by department">
                <Bars
                  empty="No departments yet."
                  data={r.departments.map((d) => ({ label: d.name, value: d.members }))}
                />
              </Card>
            </div>
          </div>
        );
      }}
    </Load>
  );
}
function Progress({ id }: { id: string }) {
  const [offset, setOffset] = useState(0),
    q = useApi(`/institutions/${id}/progress?limit=25&offset=${offset}`);
  return (
    <Card
      flush
      title="Research progress"
      description="Only projects whose researcher chose to share these figures. You never see their text, and they can see that you looked."
    >
      <Load
        q={q}
        empty={
          <Empty title="Nobody shares progress yet">A researcher turns this on in the overview of their project.</Empty>
        }
      >
        {(d) => (
          <>
            <Table
              caption="Research progress"
              rows={items(d)}
              columns={[
                {
                  key: "researcher",
                  label: "Researcher",
                  render: (p) => (
                    <>
                      <span className="font-medium">{p.researcher}</span>
                      <span className="block text-muted-foreground">{p.department}</span>
                    </>
                  ),
                },
                { key: "title", label: "Project", className: "min-w-52" },
                { key: "status", label: "Status", render: (p) => <Status value={p.status} /> },
                { key: "s", label: "Supervisors", align: "right", render: (p) => p.supervisors },
                {
                  key: "c",
                  label: "Chapters approved",
                  align: "right",
                  render: (p) => `${p.progress.chapters_approved} of ${p.progress.chapters_total}`,
                },
                {
                  key: "m",
                  label: "Milestones done",
                  align: "right",
                  render: (p) => `${p.progress.milestones_done} of ${p.progress.milestones_total}`,
                },
                {
                  key: "o",
                  label: "Overdue",
                  align: "right",
                  render: (p) =>
                    p.progress.milestones_overdue ? <Badge tone="bad">{p.progress.milestones_overdue}</Badge> : 0,
                },
              ]}
            />
            <Pager total={d.total} limit={25} offset={offset} onChange={setOffset} />
          </>
        )}
      </Load>
    </Card>
  );
}
function Details({ inst, reload }: { inst: Shape<"InstitutionOut">; reload: () => void }) {
  const [f, setF] = useState({ name: inst.name, country: inst.country, billing_email: inst.billing_email }),
    [ok, setOk] = useState(false);
  const save = useAction(async () => {
    await api.patch(`/institutions/${inst.id}`, f);
    setOk(true);
    reload();
  });
  const b = (k: keyof typeof f) => ({
    value: f[k],
    onChange: (e: { target: { value: string } }) => {
      setOk(false);
      setF({ ...f, [k]: e.target.value });
    },
  });
  return (
    <Card title="Details">
      <form
        className="max-w-xl space-y-4"
        onSubmit={(e) => {
          e.preventDefault();
          save.run();
        }}
      >
        <Field label="Name">
          <Input required minLength={2} {...b("name")} />
        </Field>
        <Field label="Country">
          <Input {...b("country")} />
        </Field>
        <Field label="Billing email">
          <Input type="email" required {...b("billing_email")} />
        </Field>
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
  );
}
function Manage({ inst, reload }: { inst: Shape<"InstitutionOut">; reload: () => void }) {
  const [tab, setTab] = useState("members");
  const seats = useApi(`/institutions/${inst.id}/seats`);
  return (
    <>
      <Load q={seats} rows={1}>
        {(s) => (
          <div className="mb-6 grid grid-cols-2 gap-3 sm:gap-4 sm:grid-cols-2">
            <Stat
              label="Premium seats in use"
              value={`${num(s.used)} of ${num(s.total)}`}
              hint={
                <span className="mt-2 block">
                  <Meter value={s.used} max={s.total} label="Seats in use" />
                </span>
              }
            />
            <Stat label="Seats free" value={num(s.free)} />
          </div>
        )}
      </Load>
      <Tabs
        tabs={["members", "departments", "progress", "report", "contract", "details"].map((t) => ({
          id: t,
          label: label(t),
        }))}
        value={tab}
        onChange={setTab}
      />
      {tab === "members" && <Members id={inst.id} onSeats={seats.reload} />}
      {tab === "departments" && <Departments id={inst.id} />}
      {tab === "progress" && <Progress id={inst.id} />}
      {tab === "report" && <Report id={inst.id} />}
      {tab === "details" && <Details inst={inst} reload={reload} />}
      {tab === "contract" && (
        <Card flush title="Contracts" description="To change seats or renew, contact us.">
          <Load q={seats}>
            {(s) =>
              !s.subscriptions.length ? (
                <Empty title="No contract yet" />
              ) : (
                <Table
                  caption="Contracts"
                  rows={s.subscriptions}
                  columns={[
                    { key: "contract_reference", label: "Reference" },
                    { key: "seats", label: "Seats", align: "right" },
                    {
                      key: "a",
                      label: "Price",
                      align: "right",
                      render: (r) => `${minor(r.unit_amount_minor, r.currency)} per seat, per ${r.interval}`,
                    },
                    { key: "s", label: "Status", render: (r) => <Status value={r.status} /> },
                    {
                      key: "p",
                      label: "Term",
                      render: (r) => `${date(r.current_period_start)} to ${date(r.current_period_end)}`,
                    },
                  ]}
                />
              )
            }
          </Load>
        </Card>
      )}
    </>
  );
}
export default function Institution() {
  const { reload: reloadMe } = useMe();
  const q = useApi("/institutions");
  const [pick, setPick] = useState("");
  const again = () => {
    q.reload();
    reloadMe();
  };
  return (
    <>
      <Load page={{ label: "Institution" }} q={q}>
        {(d) => {
          const list = items(d);
          const inst = list.find((x) => x.id === pick) ?? list.find((x) => x.my_role === "admin") ?? list[0];
          return (
            <>
              <PageHeader
                title={inst?.name ?? "Institution"}
                description={inst?.my_role === "admin" ? "Manage departments, members and Premium seats." : undefined}
                actions={
                  list.length > 1 && (
                    <Select
                      aria-label="Institution"
                      className="w-64"
                      options={list.map((x) => ({ value: x.id, label: x.name }))}
                      value={inst.id}
                      onChange={(e) => setPick(e.target.value)}
                    />
                  )
                }
              />
              <Invitations onChange={again} />
              {!inst ? (
                <Card>
                  <Empty icon={Building2} title="You are not part of an institution">
                    Universities join with an annual contract. If yours has invited you, sign in with the address they
                    used.
                  </Empty>
                </Card>
              ) : inst.my_role === "admin" ? (
                <Manage key={inst.id} inst={inst} reload={q.reload} />
              ) : (
                <div className="space-y-6">
                  {inst.my_role === "department_admin" && <Progress id={inst.id} />}
                  <Card title="Your membership">
                    <p className="mb-4 text-sm">
                      You belong to {inst.name} as {label(inst.my_role).toLowerCase()}.
                    </p>
                    <Confirm
                      label="Leave institution"
                      title={`Leave ${inst.name}?`}
                      body="You lose any Premium seat they gave you. Your projects stay in your account."
                      confirmLabel="Leave"
                      onConfirm={async () => {
                        await api.post(`/institutions/${inst.id}/leave`);
                        again();
                      }}
                    />
                  </Card>
                </div>
              )}
            </>
          );
        }}
      </Load>
    </>
  );
}
