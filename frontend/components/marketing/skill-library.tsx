"use client";
import * as React from "react";
import { Search } from "lucide-react";
import { SkillRows } from "@/components/marketing/sections";
import { Button } from "@/components/ui/button";
import { EmptyState } from "@/components/ui/empty-state";
import { Input } from "@/components/ui/input";
import { categories, skills } from "@/lib/catalogue";

export function SkillLibrary() {
  const [query, setQuery] = React.useState("");
  const words = query.toLowerCase().split(/\s+/).filter(Boolean);
  const found = skills.filter((s) => {
    const text = [s.name, s.summary, s.inputs, s.prompt, ...s.outputs].join(" ").toLowerCase();
    return words.every((w) => text.includes(w));
  });

  return (
    <div>
      <div className="relative max-w-lg">
        <Search aria-hidden className="absolute top-1/2 left-3 size-4 -translate-y-1/2 text-muted-foreground" />
        <Input
          type="search"
          aria-label="Search skills"
          placeholder="Search, for example consent form or forest plot"
          value={query}
          onChange={(e) => setQuery(e.target.value)}
          className="h-12 pl-10"
        />
      </div>
      <p role="status" className="mt-3 text-sm text-muted-foreground">
        {words.length
          ? `${found.length} of ${skills.length} skills match`
          : `${skills.length} skills in ${categories.length} groups`}
      </p>

      {found.length === 0 ? (
        <EmptyState
          className="mt-8"
          title={`No skill matches “${query}”`}
          description="Try a broader word, such as data, thesis or journal."
          action={
            <Button variant="outline" onClick={() => setQuery("")}>
              Show all skills
            </Button>
          }
        />
      ) : (
        categories.map((c) => {
          const list = found.filter((s) => s.category === c.id);
          return list.length ? (
            <section key={c.id} id={c.id} className="mt-12 grid gap-5 lg:grid-cols-[1fr_2fr] lg:gap-12">
              <div>
                <h2 className="font-heading text-2xl font-bold">{c.name}</h2>
                <p className="mt-1 text-muted-foreground">{c.line}</p>
              </div>
              <SkillRows skills={list} />
            </section>
          ) : null;
        })
      )}
    </div>
  );
}
