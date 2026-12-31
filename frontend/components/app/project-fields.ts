export const PROJECT_STATUSES = ["planning", "active", "writing", "completed", "archived"].map((v) => ({
  value: v,
  label: v[0].toUpperCase() + v.slice(1),
}));
export const MILESTONE_STATUSES = [
  { value: "todo", label: "To do" },
  { value: "in_progress", label: "In progress" },
  { value: "done", label: "Done" },
];
