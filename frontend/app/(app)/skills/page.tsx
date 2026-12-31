/* eslint-disable @typescript-eslint/no-explicit-any */
"use client";
import Link from "next/link";
import { useState } from "react";
import { ArrowRight, Search } from "lucide-react";
import { items, useApi } from "@/components/app/client";
import { Badge, Empty, Input, Load, PageHeader, Select } from "@/components/app/kit";
import { label } from "@/components/app/format";

export default function Skills() {
  const q = useApi("/skills"),
    disc = useApi("/disciplines");
  const [term, setTerm] = useState(""),
    [cat, setCat] = useState("");
  const all = items(q.data);
  const cats: any[] = q.data?.categories ?? [];
  const shown = all.filter(
    (s) =>
      (!cat || s.category === cat) &&
      (!term || `${s.name} ${s.summary} ${s.description}`.toLowerCase().includes(term.toLowerCase())),
  );
  return (
    <>
      <PageHeader
        title="Research skills"
        description="Each skill is a guided research workflow. Open one to see what it needs and what it produces, or start it straight away."
      />
      <div className="mb-6 flex flex-col gap-3 sm:flex-row">
        <div className="relative flex-1">
          <Search className="absolute top-3 left-3 size-4 text-muted-foreground" aria-hidden />
          <Input
            aria-label="Search skills"
            placeholder="Search skills"
            className="pl-9"
            value={term}
            onChange={(e) => setTerm(e.target.value)}
          />
        </div>
        <Select
          aria-label="Category"
          className="sm:w-64"
          placeholder="All categories"
          options={cats.map((c) => ({ value: c.id, label: c.name }))}
          value={cat}
          onChange={(e) => setCat(e.target.value)}
        />
      </div>
      <Load q={q} rows={6}>
        {() =>
          !shown.length ? (
            <Empty title="No skills match">Try another word or category.</Empty>
          ) : (
            <>
              {cats
                .filter((c) => shown.some((s) => s.category === c.id))
                .map((c) => (
                  <section key={c.id} className="mb-8">
                    <h2 className="mb-3 font-heading text-lg font-semibold">{c.name}</h2>
                    <div className="grid gap-3 md:grid-cols-2 xl:grid-cols-3">
                      {shown
                        .filter((s) => s.category === c.id)
                        .map((s) => (
                          <Link
                            key={s.id}
                            href={`/skills/${s.id}`}
                            className="group flex flex-col rounded-lg border border-border bg-card shadow-card p-5 outline-none transition hover:border-primary focus-visible:ring-2 focus-visible:ring-ring"
                          >
                            <span className="flex items-start justify-between gap-2 font-semibold">
                              {s.name}
                              <ArrowRight
                                className="mt-1 size-4 shrink-0 text-muted-foreground transition group-hover:translate-x-0.5"
                                aria-hidden
                              />
                            </span>
                            <span className="mt-2 line-clamp-3 text-sm leading-relaxed text-muted-foreground">
                              {s.summary}
                            </span>
                            {!s.available && (
                              <span className="mt-3">
                                <Badge tone="warn">Unavailable</Badge>
                              </span>
                            )}
                          </Link>
                        ))}
                    </div>
                  </section>
                ))}
            </>
          )
        }
      </Load>
      {items(disc.data).length > 0 && (
        <section>
          <h2 className="mb-3 font-heading text-lg font-semibold">Discipline packs</h2>
          <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
            {items(disc.data).map((d) => (
              <div key={d.id} className="rounded-lg border border-border bg-card p-4">
                <p className="font-medium">{d.name}</p>
                <p className="mt-1 text-sm text-muted-foreground">{d.subfields.slice(0, 5).map(label).join(", ")}</p>
              </div>
            ))}
          </div>
        </section>
      )}
    </>
  );
}
