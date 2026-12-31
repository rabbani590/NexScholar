import { Files, PenLine, Telescope, Users, Waypoints, type LucideIcon } from "lucide-react";

/** The research areas, in menu order. `feature` is the id under which the API counts and switches it. */
export type Area = { href: string; label: string; icon: LucideIcon; feature?: string; about: string };
export const DISCOVER: Area[] = [
  { href: "/analysis", label: "Multi-Paper Analysis", icon: Files, feature: "multi_paper", about: "Read many papers together, compare them and ask about them." },
  { href: "/graph", label: "Research Knowledge Graph", icon: Waypoints, feature: "knowledge_graph", about: "See how papers, topics, methods and findings are connected." },
  { href: "/gaps", label: "Research Gap Discovery", icon: Telescope, feature: "gap_discovery", about: "Find what is missing, with the passages that show it." },
  { href: "/team", label: "AI Research Team", icon: Users, feature: "agent_team", about: "Give one objective to a team of agents and get one report." },
];
export const WRITE: Area[] = [
  { href: "/thesis", label: "Thesis Studio", icon: PenLine, feature: "thesis_copilot", about: "Write, check and export your thesis." },
];
export const TOGETHER: Area[] = [];
export const AREAS = [...DISCOVER, ...WRITE, ...TOGETHER];
