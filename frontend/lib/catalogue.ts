/**
 * The 34 skills and eight disciplines as the public site shows them.
 * Ids, example prompts and discipline facts come from the research engine; the signed-in app reads the live list from /skills.
 */
import disciplineData from "@/lib/data/disciplines.json";
import skillData from "@/lib/data/skills.json";

export const categories = [
  { id: "discovery", name: "Research discovery", line: "Find the question, and what is already known about it." },
  { id: "design", name: "Research design", line: "Choose a method that can answer it, and prepare the study." },
  { id: "analysis", name: "Research analysis", line: "Compute, compare and show what the evidence says." },
  { id: "development", name: "Research development", line: "Write it, cite it, and keep the work repeatable." },
  {
    id: "publication",
    name: "Publication and academic growth",
    line: "Take the work to journals, funders and partners.",
  },
  { id: "support", name: "Additional capabilities", line: "Supervision, laboratory records, talks and the viva." },
] as const;

export type CategoryId = (typeof categories)[number]["id"];
export type Skill = {
  id: string;
  number: number;
  name: string;
  category: CategoryId;
  summary: string;
  inputs: string;
  outputs: string[];
  prompt: string;
};
export type Discipline = (typeof disciplineData)[number];

export const skills = skillData as Skill[];
export const disciplines: Discipline[] = disciplineData;

export const pad = (n: number) => String(n).padStart(2, "0");
export const skillsIn = (category: CategoryId) => skills.filter((s) => s.category === category);
export const skillsByNumber = (...numbers: number[]) => numbers.map((n) => skills[n - 1]);
