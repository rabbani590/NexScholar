"use client";
import { FlaskConical } from "lucide-react";
import { ChooseProject } from "@/components/app/project-list";

export default function Reproducibility() {
  return (
    <ChooseProject
      shared
      icon={FlaskConical}
      base="/reproducibility"
      title="Reproducibility Lab"
      description="Record data versions, environments and runs, and show that a result can be repeated. Choose a project."
      hint="The record belongs to a research project."
    />
  );
}
