"use client";
import { PenLine } from "lucide-react";
import { ChooseProject } from "@/components/app/project-list";

export default function Thesis() {
  return (
    <ChooseProject
      icon={PenLine}
      base="/thesis"
      title="Thesis Studio"
      description="Each project has its own thesis, from introduction to appendices. Choose the one to work on."
      hint="Your thesis chapters live inside a research project."
    />
  );
}
