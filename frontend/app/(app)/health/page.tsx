"use client";
import { HeartPulse } from "lucide-react";
import { ChooseProject } from "@/components/app/project-list";

export default function Health() {
  return (
    <ChooseProject
      shared
      icon={HeartPulse}
      base="/health"
      title="Research Health"
      description="See where a project is strong and what needs work next, with the counts behind every score. Choose a project."
      hint="Research Health looks at one research project at a time."
    />
  );
}
