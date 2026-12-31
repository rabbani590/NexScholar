/** Where nodes and their names go on the map. Pure, so that it can be tested without a browser. */
export type Place = { id: string; x: number; y: number };
type Point = { x: number; y: number };

/**
 * Fits nodes into the frame. Papers that share much sit close together and a few loose ends lie far out, so a
 * plain fit leaves the busy middle too small to read. Distances from the centre are eased to open it up;
 * directions, and which of two nodes lies further out, stay as they were.
 */
export function fit(nodes: Place[], width: number, height: number, margin = 60): Map<string, Point> {
  if (!nodes.length) return new Map();
  const middle = (v: number[]) => [...v].sort((a, b) => a - b)[v.length >> 1];
  const cx = middle(nodes.map((n) => n.x));
  const cy = middle(nodes.map((n) => n.y));
  const far = Math.max(...nodes.map((n) => Math.hypot(n.x - cx, n.y - cy))) || 1;
  const eased = nodes.map((n) => {
    const d = Math.hypot(n.x - cx, n.y - cy) / far;
    const f = d ? d ** 0.6 / d : 0;
    return { id: n.id, x: ((n.x - cx) / far) * f, y: ((n.y - cy) / far) * f };
  });
  const xs = eased.map((n) => n.x);
  const ys = eased.map((n) => n.y);
  const [x0, y0] = [Math.min(...xs), Math.min(...ys)];
  const [w, h] = [Math.max(...xs) - x0 || 1, Math.max(...ys) - y0 || 1];
  // The frame is wider than high. Each axis may stretch a little more than the other to use it.
  const s = Math.min((width - 2 * margin) / w, (height - 2 * margin) / h);
  const sx = Math.min((width - 2 * margin) / w, s * 1.5);
  const sy = Math.min((height - 2 * margin) / h, s * 1.5);
  const [ox, oy] = [(width - w * sx) / 2, (height - h * sy) / 2];
  return new Map(eased.map((n) => [n.id, { x: ox + (n.x - x0) * sx, y: oy + (n.y - y0) * sy }]));
}

export const short = (s: string, max = 38) => (s.length > max ? `${s.slice(0, max - 2)}…` : s);

/**
 * The names that fit without covering each other, tried in the given order, with the side of the node they
 * stand on. A name that would run out of the frame goes to the left. Sizes are in screen units.
 */
export function readable(
  names: (Point & { id: string; text: string; r: number })[],
  width: number,
  font = 12,
): Map<string, "left" | "right"> {
  const taken: [number, number, number, number][] = [];
  const out = new Map<string, "left" | "right">();
  for (const n of names) {
    const long = short(n.text).length * font * 0.56 + n.r + 3;
    const side = n.x + long > width && n.x - long > 0 ? "left" : "right";
    const [x0, x1] = side === "left" ? [n.x - long, n.x - n.r] : [n.x + n.r, n.x + long];
    const [y0, y1] = [n.y - font * 0.7, n.y + font * 0.7];
    if (taken.some((b) => x0 < b[2] && b[0] < x1 && y0 < b[3] && b[1] < y1)) continue;
    taken.push([x0, y0, x1, y1]);
    out.set(n.id, side);
  }
  return out;
}
