/* eslint-disable @typescript-eslint/no-explicit-any */
"use client";
import { use, useState } from "react";
import Link from "next/link";
import { FileText, Sparkles } from "lucide-react";
import { api, ApiError, saveBlob, useApi } from "@/components/app/client";
import { Badge, Button, Card, ErrorNote, LinkButton, Load, Modal, Notice, PageHeader } from "@/components/app/kit";
import { Markdown } from "@/components/app/markdown";

const Bullets = ({ list }: { list: string[] }) => (
  <ul className="list-disc space-y-1.5 pl-5 text-sm leading-relaxed">
    {list.map((x) => (
      <li key={x}>{x}</li>
    ))}
  </ul>
);
export default function Skill({ params }: { params: Promise<{ id: string }> }) {
  const { id } = use(params);
  const q = useApi(`/skills/${id}`);
  const [tpl, setTpl] = useState<{ name: string; content: string } | null>(null),
    [err, setErr] = useState<ApiError | null>(null);
  return (
    <Load page={{ href: "/skills", label: "Skills library" }} q={q}>
      {(s) => (
        <>
          <PageHeader
            back={{ href: "/skills", label: "Skills library" }}
            title={s.name}
            description={s.summary}
            actions={
              s.available && (
                <LinkButton href={`/assistant?skill=${s.id}`} icon={Sparkles}>
                  Start this skill
                </LinkButton>
              )
            }
          />
          <div className="mb-6 flex">
            <Badge tone="info">{s.category_name}</Badge>
          </div>
          {!s.available && (
            <div className="mb-6">
              <Notice tone="warn">An administrator has turned this skill off for now.</Notice>
            </div>
          )}
          {s.available && s.example_prompts.length > 0 && (
            <Card title="Example prompts" description="Choose one to open it in the assistant." className="mb-6">
              <div className="grid gap-2 md:grid-cols-2">
                {s.example_prompts.map((p: string) => (
                  <Link
                    key={p}
                    href={`/assistant?skill=${s.id}&prompt=${encodeURIComponent(p)}`}
                    className="rounded-lg border border-border px-4 py-3 text-sm leading-relaxed hover:border-primary"
                  >
                    {p}
                  </Link>
                ))}
              </div>
            </Card>
          )}
          <div className="grid gap-6 lg:grid-cols-2">
            <Card title="What it does">
              <Bullets list={s.capabilities} />
            </Card>
            <Card title="What you can give it">
              <Bullets list={s.inputs} />
            </Card>
            <Card title="What you get back">
              {s.main_output && <p className="mb-3 text-sm font-medium">{s.main_output}</p>}
              <Markdown text={s.outputs} />
            </Card>
            {s.limits.length > 0 && (
              <Card title="What it will not do">
                <Bullets list={s.limits} />
              </Card>
            )}
            {s.templates.length > 0 && (
              <Card title="Templates">
                <ErrorNote error={err} />
                <ul className="space-y-1">
                  {s.templates.map((t: any) => (
                    <li key={t.id}>
                      <Button
                        size="sm"
                        variant="ghost"
                        icon={FileText}
                        onClick={async () => {
                          setErr(null);
                          try {
                            setTpl(await api.get(`/skills/${s.id}/templates/${t.id}`));
                          } catch (e) {
                            setErr(e as ApiError);
                          }
                        }}
                      >
                        {t.name}
                      </Button>
                    </li>
                  ))}
                </ul>
              </Card>
            )}
          </div>
          <Modal wide open={!!tpl} onClose={() => setTpl(null)} title={tpl?.name ?? ""}>
            <Button
              size="sm"
              variant="outline"
              onClick={() => saveBlob(new Blob([tpl!.content], { type: "text/markdown" }), `${tpl!.name}.md`)}
            >
              Download
            </Button>
            <div className="mt-5">
              <Markdown text={tpl?.content ?? ""} />
            </div>
          </Modal>
        </>
      )}
    </Load>
  );
}
