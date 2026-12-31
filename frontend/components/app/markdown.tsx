import React from "react";

/** Small Markdown renderer. It builds React nodes, never raw HTML, so model or document text cannot inject markup. */
function inline(s: string, k = ""): React.ReactNode[] {
  const out: React.ReactNode[] = [];
  const re =
    /(`[^`]+`)|(\*\*[^*]+\*\*)|(\*[^*\s][^*]*\*)|\[([^\]]+)\]\((https?:\/\/[^\s)]+)\)|(https?:\/\/[^\s<>)\]]+)/g;
  let last = 0,
    m: RegExpExecArray | null,
    i = 0;
  while ((m = re.exec(s))) {
    if (m.index > last) out.push(s.slice(last, m.index));
    const key = `${k}${i++}`;
    const link = (href: string, t: React.ReactNode) => (
      <a
        key={key}
        href={href}
        target="_blank"
        rel="noopener noreferrer nofollow"
        className="break-words text-link underline underline-offset-2"
      >
        {t}
      </a>
    );
    if (m[1])
      out.push(
        <code key={key} className="rounded bg-muted px-1 py-0.5 text-[0.9em]">
          {m[1].slice(1, -1)}
        </code>,
      );
    else if (m[2]) out.push(<strong key={key}>{inline(m[2].slice(2, -2), key)}</strong>);
    else if (m[3]) out.push(<em key={key}>{m[3].slice(1, -1)}</em>);
    else if (m[4]) out.push(link(m[5], m[4]));
    else {
      const url = m[6].replace(/[.,;:]+$/, "");
      out.push(link(url, url));
      re.lastIndex = m.index + url.length;
    }
    last = re.lastIndex;
  }
  if (last < s.length) out.push(s.slice(last));
  return out;
}
const cells = (l: string) =>
  l
    .trim()
    .replace(/^\||\|$/g, "")
    .split("|")
    .map((c) => c.trim());

/** `top` is the level of the highest headings, so that they follow the heading above the text. */
export function Markdown({ text, top = 3 }: { text: string; top?: 2 | 3 }) {
  const High = `h${top}` as const;
  const Low = `h${top + 1}` as "h3" | "h4";
  const L = text.replace(/\r/g, "").split("\n");
  const out: React.ReactNode[] = [];
  let i = 0;
  while (i < L.length) {
    const l = L[i],
      key = i;
    if (!l.trim()) {
      i++;
      continue;
    }
    if (/^\s*```/.test(l)) {
      const b: string[] = [];
      i++;
      while (i < L.length && !/^\s*```/.test(L[i])) b.push(L[i++]);
      i++;
      out.push(
        <pre key={key} className="overflow-x-auto rounded-lg bg-muted p-4 text-[13px] leading-relaxed">
          <code>{b.join("\n")}</code>
        </pre>,
      );
      continue;
    }
    const h = l.match(/^(#{1,6})\s+(.*)/);
    if (h) {
      const c = h[1].length <= 2 ? "mt-5 font-heading text-xl font-semibold" : "mt-4 font-semibold";
      out.push(
        h[1].length <= 2 ? (
          <High key={key} className={c}>
            {inline(h[2])}
          </High>
        ) : (
          <Low key={key} className={c}>
            {inline(h[2])}
          </Low>
        ),
      );
      i++;
      continue;
    }
    const im = l.match(/^\s*!\[([^\]]*)\]\((\/api\/v1\/projects\/[\w-]+\/images\/[\w-]+)\)\s*$/); // only pictures stored in the project; never an outside address
    if (im) {
      out.push(
        <figure key={key}>
          {/* eslint-disable-next-line @next/next/no-img-element -- private picture, needs the session cookie */}
          <img src={im[2]} alt={im[1]} className="mx-auto max-h-[28rem] rounded-md" />
          <figcaption className="mt-2 text-center text-sm text-muted-foreground">{im[1]}</figcaption>
        </figure>,
      );
      i++;
      continue;
    }
    if (/^\s*([-*_])(\s*\1){2,}\s*$/.test(l)) {
      out.push(<hr key={key} className="border-border" />);
      i++;
      continue;
    }
    if (l.includes("|") && /^\s*\|?[\s:|-]+\|[\s:|-]*$/.test(L[i + 1] ?? "")) {
      const head = cells(l),
        rows: string[][] = [];
      i += 2;
      while (i < L.length && L[i].includes("|") && L[i].trim()) rows.push(cells(L[i++]));
      out.push(
        <div key={key} className="overflow-x-auto">
          <table className="w-full border-collapse text-sm">
            <thead>
              <tr>
                {head.map((c, j) => (
                  <th key={j} className="border-b border-border px-3 py-2 text-left font-medium">
                    {inline(c)}
                  </th>
                ))}
              </tr>
            </thead>
            <tbody>
              {rows.map((r, a) => (
                <tr key={a}>
                  {r.map((c, j) => (
                    <td key={j} className="border-b border-border px-3 py-2 align-top">
                      {inline(c)}
                    </td>
                  ))}
                </tr>
              ))}
            </tbody>
          </table>
        </div>,
      );
      continue;
    }
    if (/^\s*>/.test(l)) {
      const b: string[] = [];
      while (i < L.length && /^\s*>/.test(L[i])) b.push(L[i++].replace(/^\s*>\s?/, ""));
      out.push(
        <blockquote key={key} className="rounded-lg bg-muted px-4 py-3 text-muted-foreground">
          {inline(b.join(" "))}
        </blockquote>,
      );
      continue;
    }
    const li = /^(\s*)([-*+]|\d+[.)])\s+(.*)/;
    if (li.test(l)) {
      const ord = /^\s*\d/.test(l);
      const its: { d: number; t: string }[] = [];
      while (i < L.length && L[i].trim()) {
        const m = L[i].match(li);
        if (m) its.push({ d: Math.min(3, Math.floor(m[1].length / 2)), t: m[3] });
        else if (its.length) its[its.length - 1].t += " " + L[i].trim();
        i++;
      }
      const c = its.map((x, j) => (
        <li key={j} style={{ marginLeft: `${x.d * 1.25}rem` }}>
          {inline(x.t)}
        </li>
      ));
      out.push(
        ord ? (
          <ol key={key} start={parseInt(l.trim())} className="list-decimal space-y-1 pl-6">
            {c}
          </ol>
        ) : (
          <ul key={key} className="list-disc space-y-1 pl-6">
            {c}
          </ul>
        ),
      );
      continue;
    }
    const p: string[] = [];
    while (i < L.length && L[i].trim() && !/^(#{1,6}\s|\s*```|\s*>|\s*([-*+]|\d+[.)])\s)/.test(L[i])) p.push(L[i++]);
    if (!p.length) p.push(L[i++]);
    out.push(<p key={key}>{inline(p.join(" "))}</p>);
  }
  return <div className="space-y-3 text-[15px] leading-7 break-words">{out}</div>;
}
