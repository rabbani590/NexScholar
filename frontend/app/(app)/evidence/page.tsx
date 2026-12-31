"use client";
import { ShieldCheck } from "lucide-react";
import { ChooseProject } from "@/components/app/project-list";

export default function Evidence() {
  return (
    <ChooseProject
      shared
      icon={ShieldCheck}
      base="/evidence"
      title="Evidence Intelligence"
      description="Follow each claim of your project back to its source, page and words, and see what speaks against it. Choose a project."
      hint="The evidence record belongs to a research project."
    />
  );
}
