"use client";
import { useMemo, useRef, useState } from "react";
import { Maximize, Minus, Plus } from "lucide-react";
import { IconButton } from "./kit";
import { label } from "./format";
import { cn } from "@/lib/utils";

export type GNode = {
  id: string;
  type: string;
  label: string;
  year: number | null;
  degree: number;
  x: number;
  y: number;
  retracted: boolean;
};
export type GLink = { id: string; from_id: string; to_id: string; type: string; standing: string };

/** Colour groups. The legend and the details always name the type, so colour carries nothing alone. */
const GROUP: Record<string, number> = {
  paper: 1,
  topic: 2,
  theory: 2,
  question: 2,
  method: 3,
  dataset: 3,
  author: 4,
  journal: 4,
  venue: 4,
  institution: 4,
  finding: 5,
  limitation: 5,
  opportunity: 5,
  gap: 5,
};
const FILL = ["fill-muted-foreground", "fill-chart-1", "fill-chart-2", "fill-chart-3", "fill-chart-4", "fill-chart-5"],
  DOT = ["bg-muted-foreground", "bg-chart-1", "bg-chart-2", "bg-chart-3", "bg-chart-4", "bg-chart-5"];
export const dot = (type: string) => DOT[GROUP[type] ?? 0];
const W = 1000,
  H = 620;

/** The map: drag to move, wheel or buttons to zoom, click or Enter to open a node. Places come from the server, so the picture is the same each time. */
export function GraphCanvas({
  nodes,
  links,
  selected,
  onSelect,
}: {
  nodes: GNode[];
  links: GLink[];
  selected: string | null;
  onSelect: (id: string) => void;
}) {
  const [view, setView] = useState({ x: 0, y: 0, k: 1 }),
    drag = useRef<{ x: number; y: number; vx: number; vy: number; moved: boolean } | null>(null),
    svg = useRef<SVGSVGElement>(null);
  const at = useMemo(() => {
    const xs = nodes.map((n) => n.x),
      ys = nodes.map((n) => n.y),
      x0 = Math.min(...xs),
      y0 = Math.min(...ys),
      w = Math.max(...xs) - x0 || 1,
      h = Math.max(...ys) - y0 || 1;
    const s = Math.min((W - 100) / w, (H - 80) / h),
      ox = (W - w * s) / 2,
      oy = (H - h * s) / 2;
    return new Map(nodes.map((n) => [n.id, { x: ox + (n.x - x0) * s, y: oy + (n.y - y0) * s }]));
  }, [nodes]);
  const near = useMemo(() => {
    const s = new Set<string>();
    if (selected)
      for (const l of links) {
        if (l.from_id === selected) s.add(l.to_id);
        if (l.to_id === selected) s.add(l.from_id);
      }
    return s;
  }, [links, selected]);
  const zoom = (f: number, px = W / 2, py = H / 2) =>
    setView((v) => {
      const k = Math.min(12, Math.max(0.5, v.k * f)),
        r = k / v.k;
      return { k, x: px - (px - v.x) * r, y: py - (py - v.y) * r };
    });
  const point = (e: { clientX: number; clientY: number }) => {
    const b = svg.current!.getBoundingClientRect(),
      s = Math.min(b.width / W, b.height / H);
    return { x: (e.clientX - b.left - (b.width - W * s) / 2) / s, y: (e.clientY - b.top - (b.height - H * s) / 2) / s };
  };
  const named = new Set(
    [...nodes]
      .sort((a, b) => b.degree - a.degree)
      .slice(0, Math.round(10 * view.k))
      .map((n) => n.id),
  );
  return (
    <div className="relative overflow-hidden rounded-lg border border-border bg-card shadow-card">
      <svg
        ref={svg}
        viewBox={`0 0 ${W} ${H}`}
        className="h-[62dvh] min-h-80 w-full cursor-grab touch-none select-none active:cursor-grabbing"
        role="group"
        aria-label={`Map with ${nodes.length} nodes and ${links.length} relationships`}
        onWheel={(e) => {
          const p = point(e);
          zoom(e.deltaY < 0 ? 1.15 : 1 / 1.15, p.x, p.y);
        }}
        onPointerDown={(e) => {
          const p = point(e);
          drag.current = { ...p, vx: view.x, vy: view.y, moved: false };
        }}
        onPointerMove={(e) => {
          const d = drag.current;
          if (!d) return;
          const p = point(e);
          if (!d.moved && Math.hypot(p.x - d.x, p.y - d.y) < 4) return;
          d.moved = true;
          setView((v) => ({ ...v, x: d.vx + p.x - d.x, y: d.vy + p.y - d.y }));
        }}
        onPointerUp={() => {
          setTimeout(() => {
            drag.current = null;
          });
        }}
        onPointerLeave={() => {
          drag.current = null;
        }}
      >
        <g transform={`translate(${view.x} ${view.y}) scale(${view.k})`}>
          {links.map((l) => {
            const a = at.get(l.from_id),
              b = at.get(l.to_id);
            if (!a || !b) return null;
            const on = selected && (l.from_id === selected || l.to_id === selected);
            return (
              <line
                key={l.id}
                x1={a.x}
                y1={a.y}
                x2={b.x}
                y2={b.y}
                vectorEffect="non-scaling-stroke"
                strokeWidth={on ? 2 : 1}
                strokeDasharray={l.standing === "inferred" ? "4 4" : undefined}
                className={cn(
                  l.type === "may_contradict" ? "stroke-destructive" : on ? "stroke-primary" : "stroke-input",
                  selected && !on ? "opacity-20" : "opacity-60",
                )}
              />
            );
          })}
          {nodes.map((n) => {
            const p = at.get(n.id)!,
              r = (4 + Math.min(8, Math.sqrt(n.degree) * 1.6)) / Math.sqrt(view.k),
              dim = selected && n.id !== selected && !near.has(n.id),
              show = n.id === selected || (near.has(n.id) && near.size < 25) || (!selected && named.has(n.id));
            return (
              <g
                key={n.id}
                role="button"
                tabIndex={0}
                aria-label={`${label(n.type)}: ${n.label}`}
                aria-pressed={n.id === selected}
                onClick={() => {
                  if (!drag.current?.moved) onSelect(n.id);
                }}
                onKeyDown={(e) => {
                  if (e.key === "Enter" || e.key === " ") {
                    e.preventDefault();
                    onSelect(n.id);
                  }
                }}
                className={cn("group cursor-pointer outline-none", dim && "opacity-25")}
              >
                <title>{`${label(n.type)}: ${n.label}`}</title>
                {n.type === "paper" ? (
                  <circle
                    cx={p.x}
                    cy={p.y}
                    r={r}
                    className={cn(FILL[1], "stroke-card group-focus-visible:stroke-ring")}
                    strokeWidth={2 / view.k}
                  />
                ) : (
                  <rect
                    x={p.x - r * 0.85}
                    y={p.y - r * 0.85}
                    width={r * 1.7}
                    height={r * 1.7}
                    rx={r * 0.35}
                    className={cn(FILL[GROUP[n.type] ?? 0], "stroke-card group-focus-visible:stroke-ring")}
                    strokeWidth={2 / view.k}
                  />
                )}
                {n.id === selected && (
                  <circle
                    cx={p.x}
                    cy={p.y}
                    r={r + 4 / view.k}
                    className="fill-none stroke-primary"
                    strokeWidth={2 / view.k}
                  />
                )}
                {show && (
                  <text
                    x={p.x + r + 3 / view.k}
                    y={p.y + 4 / view.k}
                    fontSize={12 / view.k}
                    className="pointer-events-none fill-foreground stroke-card [paint-order:stroke]"
                    strokeWidth={3 / view.k}
                  >
                    {n.label.length > 38 ? `${n.label.slice(0, 36)}…` : n.label}
                  </text>
                )}
              </g>
            );
          })}
        </g>
      </svg>
      <div className="absolute right-3 bottom-3 flex flex-col rounded-lg border border-border bg-card">
        <IconButton label="Zoom in" icon={Plus} onClick={() => zoom(1.4)} />
        <IconButton label="Zoom out" icon={Minus} onClick={() => zoom(1 / 1.4)} />
        <IconButton label="Show everything" icon={Maximize} onClick={() => setView({ x: 0, y: 0, k: 1 })} />
      </div>
    </div>
  );
}
