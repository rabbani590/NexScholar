"use client";
import Link from "next/link";
import { PenLine } from "lucide-react";
import { items } from "@/components/app/client";
import { Card, Empty, LinkButton, Load, PageHeader, Status } from "@/components/app/kit";
import { useProjects } from "@/components/app/session";
export default function Thesis() {
  const q = useProjects();
  return <><PageHeader title="Thesis workspace" description="Each project has its own thesis, from introduction to appendices. Choose the one to work on." /><Load q={q} empty={<Card><Empty icon={PenLine} title="Create a project first" action={<LinkButton href="/projects?new=1">New project</LinkButton>}>Your thesis chapters live inside a research project.</Empty></Card>}>{(d) => <ul className="grid gap-4 md:grid-cols-2">{items(d).filter((p) => p.status !== "archived").map((p) => <li key={p.id}><Link href={`/thesis/${p.id}`} className="flex items-start justify-between gap-3 rounded-lg border border-border bg-card shadow-card p-5 hover:border-primary"><span><span className="font-semibold">{p.title}</span><span className="mt-1 block text-sm text-muted-foreground">{p.domain}</span></span><Status value={p.status} /></Link></li>)}</ul>}</Load></>;
}
