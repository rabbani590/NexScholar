import {
  BellRing,
  BookMarked,
  CalendarRange,
  Files,
  FlaskConical,
  GraduationCap,
  Handshake,
  HeartPulse,
  Mic,
  NotebookPen,
  PenLine,
  ShieldCheck,
  Telescope,
  Users,
  Waypoints,
  type LucideIcon,
} from "lucide-react";

/** The research areas, in menu order. `feature` is the id under which the API counts and switches it. */
export type Area = { href: string; label: string; icon: LucideIcon; feature?: string; about: string };
export const DISCOVER: Area[] = [
  {
    href: "/analysis",
    label: "Multi-Paper Analysis",
    icon: Files,
    feature: "multi_paper",
    about: "Read many papers together, compare them and ask about them.",
  },
  {
    href: "/graph",
    label: "Research Knowledge Graph",
    icon: Waypoints,
    feature: "knowledge_graph",
    about: "See how papers, topics, methods and findings are connected.",
  },
  {
    href: "/gaps",
    label: "Research Gap Discovery",
    icon: Telescope,
    feature: "gap_discovery",
    about: "Find what is missing, with the passages that show it.",
  },
  {
    href: "/team",
    label: "AI Research Team",
    icon: Users,
    feature: "agent_team",
    about: "Give one objective to a team of agents and get one report.",
  },
  {
    href: "/alerts",
    label: "Research Alerts",
    icon: BellRing,
    feature: "alerts",
    about: "Hear about new papers, citations, corrections and retractions.",
  },
];
export const WRITE: Area[] = [
  {
    href: "/thesis",
    label: "Thesis Studio",
    icon: PenLine,
    feature: "thesis_copilot",
    about: "Write, check and export your thesis.",
  },
  {
    href: "/proposals",
    label: "Proposal Builder",
    icon: NotebookPen,
    feature: "proposal_builder",
    about: "Build a proposal for your field from what your project holds.",
  },
  {
    href: "/journals",
    label: "Journal Finder",
    icon: BookMarked,
    feature: "journal_finder",
    about: "Find journals that fit, with a source for every fact.",
  },
  {
    href: "/viva",
    label: "Viva Simulator",
    icon: Mic,
    feature: "viva",
    about: "Practise your defence with questions about your own thesis.",
  },
];
export const TOGETHER: Area[] = [
  {
    href: "/supervisor",
    label: "Supervisor Collaboration",
    icon: GraduationCap,
    about: "Submit chapters, send reports and get feedback and approval.",
  },
  {
    href: "/planner",
    label: "PhD Journey Planner",
    icon: CalendarRange,
    feature: "planner",
    about: "Stages, tasks, meetings and reminders on one timeline.",
  },
  {
    href: "/collaboration",
    label: "Research Collaboration",
    icon: Handshake,
    feature: "collaboration",
    about: "Share a project, discuss it and see who did what.",
  },
];
export const TRUST: Area[] = [
  {
    href: "/evidence",
    label: "Evidence Intelligence",
    icon: ShieldCheck,
    feature: "evidence",
    about: "Trace each claim to its source and see what contradicts it.",
  },
  {
    href: "/reproducibility",
    label: "Reproducibility Lab",
    icon: FlaskConical,
    feature: "reproducibility",
    about: "Record data, environments and runs, and repeat your results.",
  },
  {
    href: "/health",
    label: "Research Health",
    icon: HeartPulse,
    feature: "research_health",
    about: "Eight separate scores that show where your project needs work.",
  },
];
export const AREAS = [...DISCOVER, ...WRITE, ...TRUST, ...TOGETHER];
