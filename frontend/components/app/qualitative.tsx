"use client";
import { useState } from "react";
import { MessagesSquare, Plus, Trash2 } from "lucide-react";
import { type AnswerOf, api, items, type Shape, useAction, useApi } from "./client";
import {
  Badge,
  Button,
  Card,
  Confirm,
  Empty,
  ErrorNote,
  Field,
  Input,
  Load,
  Modal,
  Notice,
  Select,
  Tabs,
  Textarea,
} from "./kit";
import { Result } from "./result";
import { date, label } from "./format";

type Base = `/statistics/qualitative/${string}`;
type View = AnswerOf<Base>;
type Code = Shape<"CodeRow">;
type Theme = Exclude<View["data"]["themes"], number | null | undefined>[number];
type BookCall = React.ComponentProps<typeof Load<View>>["q"];
/** The server gives a number in the overview and the rows in the view of their own. */
const rowsOf = <T,>(x: number | T[] | null | undefined): T[] => (Array.isArray(x) ? x : []);

export function Qualitative() {
  const q = useApi("/statistics/qualitative?limit=100");
  const [open, setOpen] = useState<string | null>(null),
    [title, setTitle] = useState(""),
    [approach, setApproach] = useState("");
  const add = useAction(async () => {
    const r = await api.post("/statistics/qualitative", { title, approach: approach || null });
    setTitle("");
    setApproach("");
    q.reload();
    setOpen(r.id);
  });
  if (open)
    return (
      <Workspace
        id={open}
        back={() => {
          setOpen(null);
          q.reload();
        }}
      />
    );
  return (
    <div className="grid items-start gap-6 lg:grid-cols-[1fr_20rem]">
      <Card title="Coding projects">
        <Load
          q={q}
          empty={
            <Empty icon={MessagesSquare} title="No coding projects yet">
              Start one to code interviews, focus groups or documents by hand.
            </Empty>
          }
        >
          {(d) => (
            <ul className="-my-3 divide-y divide-border">
              {items(d).map((x) => (
                <li key={x.id} className="flex items-center gap-3 py-3">
                  <button type="button" className="min-w-0 flex-1 text-left" onClick={() => setOpen(x.id)}>
                    <span className="block font-medium text-link underline underline-offset-2 hover:decoration-2">
                      {x.title}
                    </span>
                    <span className="text-sm text-muted-foreground">
                      {[x.approach, date(x.created_at)].filter(Boolean).join(" · ")}
                    </span>
                  </button>
                  <Confirm
                    iconOnly
                    icon={Trash2}
                    label="Delete coding project"
                    title="Delete this coding project?"
                    body="Its codes, coded passages and themes are removed. The uploaded transcripts stay in your documents."
                    confirmLabel="Delete"
                    onConfirm={async () => {
                      await api.del(`/statistics/qualitative/${x.id}`);
                      q.reload();
                    }}
                  />
                </li>
              ))}
            </ul>
          )}
        </Load>
      </Card>
      <Card title="New coding project">
        <form
          className="space-y-4"
          onSubmit={(e) => {
            e.preventDefault();
            add.run();
          }}
        >
          <Field label="Title">
            <Input required maxLength={300} value={title} onChange={(e) => setTitle(e.target.value)} />
          </Field>
          <Field label="Approach (optional)">
            <Input
              placeholder="Reflexive thematic analysis"
              value={approach}
              onChange={(e) => setApproach(e.target.value)}
            />
          </Field>
          <ErrorNote error={add.error} />
          <Button type="submit" pending={add.pending}>
            Create
          </Button>
        </form>
      </Card>
    </div>
  );
}

function Workspace({ id, back }: { id: string; back: () => void }) {
  const base = `/statistics/qualitative/${id}` as const;
  const [tab, setTab] = useState("code"),
    [tick, setTick] = useState(0),
    [doc, setDoc] = useState("");
  const st = useApi(`${base}?_=${tick}`),
    book = useApi(`${base}?view=codebook&_=${tick}`),
    docs = useApi("/documents?limit=100&status=ready");
  const bump = () => setTick((t) => t + 1);
  const [pick, setPick] = useState(""),
    [done, setDone] = useState<AnswerOf<`${Base}/transcripts`, "post"> | null>(null);
  const add = useAction(async () => {
    const r = await api.post(`${base}/transcripts`, { document_ids: [pick] });
    setDone(r);
    setPick("");
    bump();
  });
  const codes = rowsOf(book.data?.data.codes).filter((c) => c.status === "active");
  return (
    <>
      <div className="mb-4 flex flex-wrap items-center gap-3">
        <Button variant="ghost" onClick={back}>
          All coding projects
        </Button>
        <h2 className="font-heading text-xl font-semibold">{st.data?.title}</h2>
      </div>
      <Tabs
        tabs={[
          { id: "code", label: "Transcripts" },
          { id: "book", label: "Codebook" },
          { id: "themes", label: "Themes" },
          { id: "counts", label: "Counts" },
        ]}
        value={tab}
        onChange={setTab}
      />
      <Load q={st}>
        {(s) => (
          <>
            {tab === "code" && (
              <div className="grid items-start gap-6 lg:grid-cols-[18rem_1fr]">
                <Card title="Transcripts">
                  <ul className="mb-4 space-y-1">
                    {(s.data.documents ?? []).map((d) => (
                      <li key={d.id}>
                        <button
                          type="button"
                          onClick={() => setDoc(d.id)}
                          aria-pressed={doc === d.id}
                          className={`w-full rounded-lg px-3 py-2 text-left text-sm ${doc === d.id ? "bg-accent text-accent-foreground" : "hover:bg-muted"}`}
                        >
                          <span className="block truncate font-medium">{d.name}</span>
                          <span className="text-xs text-muted-foreground">
                            {d.coded_segments} of {d.segments} passages coded
                          </span>
                        </button>
                      </li>
                    ))}
                  </ul>
                  <form
                    className="space-y-3"
                    onSubmit={(e) => {
                      e.preventDefault();
                      add.run();
                    }}
                  >
                    <Field label="Add a transcript">
                      <Select
                        required
                        placeholder="Choose a document"
                        options={items(docs.data)
                          .filter((d) => [".txt", ".docx", ".pdf"].includes(d.ext))
                          .map((d) => ({ value: d.id, label: d.filename }))}
                        value={pick}
                        onChange={(e) => setPick(e.target.value)}
                      />
                    </Field>
                    <ErrorNote error={add.error} />
                    <Button type="submit" size="sm" variant="outline" icon={Plus} pending={add.pending}>
                      Add
                    </Button>
                  </form>
                  {done && (
                    <div className="mt-4 space-y-2">
                      {(done.documents ?? [])
                        .filter((d) => Object.keys(d.possible_identifiers ?? {}).length)
                        .map((d) => (
                          <Notice key={d.id} tone="warn" title="Possible names or contact details">
                            Found in {d.name}:{" "}
                            {Object.entries(d.possible_identifiers ?? {})
                              .map(([k, n]) => `${label(k)} (${n})`)
                              .join(", ")}
                            . Replace them in the file before you share anything from it.
                          </Notice>
                        ))}
                    </div>
                  )}
                </Card>
                {doc ? (
                  <Transcript key={doc} base={base} doc={doc} codes={codes} onCoded={bump} />
                ) : (
                  <Card>
                    <Empty icon={MessagesSquare} title="Choose a transcript">
                      Select words in a passage to code them.
                    </Empty>
                  </Card>
                )}
              </div>
            )}
            {tab === "book" && <Codebook base={base} q={book} onChange={bump} />}
            {tab === "themes" && <Themes base={base} tick={tick} themes={rowsOf(s.data.themes)} onChange={bump} />}
            {tab === "counts" && <Counts base={base} tick={tick} />}
          </>
        )}
      </Load>
    </>
  );
}

function Transcript({ base, doc, codes, onCoded }: { base: Base; doc: string; codes: Code[]; onCoded: () => void }) {
  const q = useApi(`${base}/transcripts/${doc}`);
  const [sel, setSel] = useState<{ n: number; quote: string } | null>(null),
    [code, setCode] = useState(""),
    [memo, setMemo] = useState(""),
    [mine, setMine] = useState<Record<number, string[]>>({});
  const save = useAction(async () => {
    const r = await api.post(`${base}/codings`, {
      code,
      document: doc,
      segment: sel!.n,
      quote: sel!.quote,
      memo: memo || null,
    });
    setMine((m) => ({ ...m, [sel!.n]: [...(m[sel!.n] ?? []), `${r.coding.id}: ${code}`] }));
    setSel(null);
    setMemo("");
    onCoded();
  });
  const grab = (n: number, text: string) => {
    const s = window.getSelection()?.toString().trim() ?? "";
    save.setError(null);
    setSel({ n, quote: s && text.includes(s) ? s : text });
  };
  return (
    <Card
      title={q.data?.name ?? "Transcript"}
      description="Select the words you want to code, then choose Code. With nothing selected, the whole passage is coded."
    >
      <Load q={q}>
        {(d) => (
          <ol className="-my-3 divide-y divide-border">
            {d.segments.map((s) => (
              <li key={s.n} className="flex gap-4 py-3">
                <span className="w-8 shrink-0 pt-0.5 text-right text-xs text-muted-foreground tabular-nums">{s.n}</span>
                <div className="min-w-0 flex-1">
                  {s.speaker && <p className="text-xs font-semibold">{s.speaker}</p>}
                  <p className="text-[15px] leading-relaxed whitespace-pre-wrap">{s.text}</p>
                  {mine[s.n] && (
                    <p className="mt-1.5 flex flex-wrap gap-1">
                      {mine[s.n].map((c, i) => (
                        <Badge key={i} tone="info">
                          {c}
                        </Badge>
                      ))}
                    </p>
                  )}
                </div>
                <Button
                  size="sm"
                  variant="ghost"
                  onMouseDown={(e) => e.preventDefault()}
                  onClick={() => grab(s.n, s.text)}
                >
                  Code
                </Button>
              </li>
            ))}
          </ol>
        )}
      </Load>
      <Modal open={!!sel} onClose={() => setSel(null)} title="Code this passage">
        {sel && (
          <form
            className="space-y-4"
            onSubmit={(e) => {
              e.preventDefault();
              save.run();
            }}
          >
            <blockquote className="max-h-40 overflow-y-auto border-l-2 border-primary pl-3 text-sm leading-relaxed">
              {sel.quote}
            </blockquote>
            {codes.length ? (
              <>
                <Field label="Code">
                  <Select
                    required
                    placeholder="Choose a code"
                    options={codes.map((c) => c.code)}
                    value={code}
                    onChange={(e) => setCode(e.target.value)}
                  />
                </Field>
                <Field label="Memo (optional)">
                  <Textarea rows={3} value={memo} onChange={(e) => setMemo(e.target.value)} />
                </Field>
                <ErrorNote error={save.error} />
                <Button type="submit" pending={save.pending}>
                  Save
                </Button>
              </>
            ) : (
              <Notice tone="warn">Add a code to the codebook first.</Notice>
            )}
          </form>
        )}
      </Modal>
    </Card>
  );
}

function Codebook({ base, q, onChange }: { base: Base; q: BookCall; onChange: () => void }) {
  const blank = { name: "", definition: "", include: "", exclude: "", reason: "" };
  const [f, setF] = useState(blank),
    [editing, setEditing] = useState(false);
  const save = useAction(async () => {
    await api.post(`${base}/codes`, { ...Object.fromEntries(Object.entries(f).filter(([, v]) => v)), name: f.name });
    setF(blank);
    setEditing(false);
    onChange();
  });
  const bind = (k: keyof typeof blank) => ({
    value: f[k],
    onChange: (e: { target: { value: string } }) => setF({ ...f, [k]: e.target.value }),
  });
  return (
    <div className="grid items-start gap-6 lg:grid-cols-[1fr_22rem]">
      <Card title="Codes">
        <Load q={q}>
          {(d) =>
            rowsOf(d.data.codes).length ? (
              <ul className="-my-3 divide-y divide-border">
                {rowsOf(d.data.codes).map((c) => (
                  <li key={c.code} className="flex items-start gap-3 py-3">
                    <div className="min-w-0 flex-1">
                      <p className="font-medium">{c.code}</p>
                      {c.definition && <p className="mt-0.5 text-sm text-muted-foreground">{c.definition}</p>}
                    </div>
                    <Badge>{c.segments} passages</Badge>
                    <Button
                      size="sm"
                      variant="ghost"
                      onClick={() => {
                        setEditing(true);
                        setF({
                          name: c.code,
                          definition: c.definition ?? "",
                          include: c.include ?? "",
                          exclude: c.exclude ?? "",
                          reason: "",
                        });
                      }}
                    >
                      Edit
                    </Button>
                  </li>
                ))}
              </ul>
            ) : (
              <Empty title="No codes yet">
                Write each code with a definition, so that you apply it the same way every time.
              </Empty>
            )
          }
        </Load>
      </Card>
      <Card title={editing ? "Change code" : "Add a code"}>
        <form
          className="space-y-4"
          onSubmit={(e) => {
            e.preventDefault();
            save.run();
          }}
        >
          <Field label="Name">
            <Input required disabled={editing} {...bind("name")} />
          </Field>
          <Field label="Definition">
            <Textarea rows={3} {...bind("definition")} />
          </Field>
          <Field label="Use when">
            <Textarea rows={2} {...bind("include")} />
          </Field>
          <Field label="Do not use when">
            <Textarea rows={2} {...bind("exclude")} />
          </Field>
          {editing && (
            <Field label="Reason for the change">
              <Input required {...bind("reason")} />
            </Field>
          )}
          <ErrorNote error={save.error} />
          <div className="flex gap-2">
            <Button type="submit" pending={save.pending}>
              Save
            </Button>
            {editing && (
              <Button
                type="button"
                variant="ghost"
                onClick={() => {
                  setEditing(false);
                  setF(blank);
                }}
              >
                Cancel
              </Button>
            )}
          </div>
        </form>
      </Card>
    </div>
  );
}

function Themes({ base, tick, themes, onChange }: { base: Base; tick: number; themes: Theme[]; onChange: () => void }) {
  const q = useApi(themes.length ? `${base}?view=trace&_=${tick}` : null);
  const [f, setF] = useState({ name: "", claim: "", support: "", contrary: "" });
  const ids = (s: string) => s.split(/[\s,]+/).filter(Boolean);
  const save = useAction(async () => {
    await api.post(`${base}/themes`, {
      name: f.name,
      claim: f.claim,
      support: ids(f.support),
      contrary: ids(f.contrary),
    });
    setF({ name: "", claim: "", support: "", contrary: "" });
    onChange();
  });
  return (
    <div className="grid items-start gap-6 lg:grid-cols-[1fr_22rem]">
      <Card title="Themes and their evidence">
        {!themes.length ? (
          <Empty title="No themes yet">A theme needs at least one coded passage as support.</Empty>
        ) : (
          <Load q={q}>{(d) => <Result data={d.data.themes} />}</Load>
        )}
      </Card>
      <Card title="Add a theme">
        <form
          className="space-y-4"
          onSubmit={(e) => {
            e.preventDefault();
            save.run();
          }}
        >
          <Field label="Name">
            <Input required value={f.name} onChange={(e) => setF({ ...f, name: e.target.value })} />
          </Field>
          <Field label="Claim">
            <Textarea required rows={3} value={f.claim} onChange={(e) => setF({ ...f, claim: e.target.value })} />
          </Field>
          <Field label="Supporting passages" hint="The ids shown after coding, such as C1, C4">
            <Input required value={f.support} onChange={(e) => setF({ ...f, support: e.target.value })} />
          </Field>
          <Field label="Contrary passages (optional)">
            <Input value={f.contrary} onChange={(e) => setF({ ...f, contrary: e.target.value })} />
          </Field>
          <ErrorNote error={save.error} />
          <Button type="submit" pending={save.pending}>
            Save theme
          </Button>
        </form>
      </Card>
    </div>
  );
}

function Counts({ base, tick }: { base: Base; tick: number }) {
  const sat = useApi(`${base}?view=saturation&_=${tick}`);
  const [by, setBy] = useState<"document" | "speaker">("document"),
    [out, setOut] = useState<AnswerOf<`${Base}/content-analysis`, "post"> | null>(null);
  const run = useAction(async () => setOut(await api.post(`${base}/content-analysis`, { by })));
  return (
    <div className="space-y-6">
      <Card
        title="Code frequencies"
        actions={
          <>
            <Select
              aria-label="Count by"
              className="w-36"
              options={[
                { value: "document", label: "By document" },
                { value: "speaker", label: "By speaker" },
              ]}
              value={by}
              onChange={(e) => setBy(e.target.value as typeof by)}
            />
            <Button size="sm" pending={run.pending} onClick={() => run.run()}>
              Count
            </Button>
          </>
        }
      >
        <ErrorNote error={run.error} />
        {out ? (
          <Result data={out} />
        ) : (
          <p className="text-sm text-muted-foreground">
            Counts how often each code appears, and which codes share a passage.
          </p>
        )}
      </Card>
      <Card title="New codes in each transcript">
        <Load q={sat}>{(d) => <Result data={d.data} />}</Load>
      </Card>
    </div>
  );
}
