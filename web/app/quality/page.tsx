"use client";
import Link from "next/link";
import { useEffect, useState } from "react";
import { api, fmt } from "@/lib/api";
import { useBoxLink } from "@/lib/nav";
import { Loading, PageHead, Stat, Tip, Toast } from "@/lib/ui";

type Rates = {
  items: number; labelled: number; useful: number; irrelevant: number; duplicate: number; misinterpreted: number;
  precision: number | null; p_at_5: number | null;
};
type Row = Rates & { id: number; title: string; kind: string; cadence: string; status: string; window_end: string };
type Q = { total: Rates; briefings: Row[]; sections: Record<string, Rates>; people: Record<string, Rates>; missed: { url: string; by: string; note: string | null; at: string }[] };

const pct = (v: number | null) => (v === null ? "–" : `${Math.round(v * 100)}%`);
const LABELS = ["useful", "irrelevant", "duplicate", "misinterpreted"] as const;
const SECTION: Record<string, string> = { holdings: "Holdings", macro: "Macro", opportunities: "Opportunities", watching: "Watching" };
const MIN_LABELS = 3; // fewer labels than this make a percentage meaningless

export default function Quality() {
  const [q, setQ] = useState<Q | null>(null);
  const [err, setErr] = useState("");
  const [hover, setHover] = useState<number | null>(null);
  const link = useBoxLink();
  useEffect(() => { api<Q>("/api/quality").then(setQ).catch((e) => setErr(String(e))); }, []);
  if (!q) return err ? <Toast msg={err} /> : <Loading />;
  const t = q.total;
  const charted = q.briefings.filter((b) => b.labelled >= MIN_LABELS);
  return (
    <>
      <PageHead
        back="/digests" crumbs={<><Link href="/digests">Briefings</Link> / Quality</>}
        title="Briefing quality"
        sub="How useful the briefings are, measured by the club's own labels on each item. It shows whether changes to sources, links and scoring make briefings better. Labels never change the scoring by themselves."
      />
      <div className="stats">
        <Stat value={`${t.labelled} / ${t.items}`} label="Items labelled" hint="Each item counts once, by its latest label. Briefing items from replays are left out." />
        <Stat value={pct(t.precision)} label="Useful" hint="Share of labelled items marked useful (precision). Higher is better." />
        <Stat value={pct(t.p_at_5)} label="Useful in the top 5" hint="Share of the five highest-ranked items marked useful, among those labelled. The top of the briefing matters most." />
        <Stat value={q.missed.length} label="Missed events reported" hint="Events someone reported as missing from a briefing (the box under each briefing's items). They measure recall." />
      </div>

      {t.labelled === 0 ? (
        <div className="card empty">No labels yet. Open a briefing and mark each item useful, irrelevant, duplicate or misinterpreted; this page fills in as you go.</div>
      ) : (
        <>
          {charted.length > 0 && (
            <div className="card">
              <div className="card-head"><h3>Useful share per briefing</h3><span className="small faint">briefings with at least {MIN_LABELS} labels · hover a bar, click to open</span></div>
              <div className="q-chart" onMouseLeave={() => setHover(null)}>
                <span className="q-guide" style={{ bottom: "50%" }}><span>50%</span></span>
                {charted.map((b, i) => (
                  <div key={b.id} {...link(`/digests/${b.id}`)} className="q-bar box-link" onMouseEnter={() => setHover(i)}>
                    <span className="fill" style={{ height: `${Math.max(2, (b.precision ?? 0) * 100)}%` }} />
                    {hover === i && (
                      <span className="q-tip">
                        <b>{b.title}</b>
                        <span>{pct(b.precision)} useful · {b.labelled} of {b.items} labelled · top 5: {pct(b.p_at_5)}</span>
                      </span>
                    )}
                  </div>
                ))}
              </div>
              <div className="q-axis"><span>{charted[0].title}</span><span>{charted[charted.length - 1].title}</span></div>
            </div>
          )}

          <div className="card">
            <div className="card-head"><h3>By briefing</h3><span className="small faint">click a row to keep labelling</span></div>
            <div className="table-wrap"><table>
              <thead><tr><th>Briefing</th><th className="num">Labelled</th>{LABELS.map((l) => <th key={l} className="num">{l}</th>)}<th className="num">Useful</th><th className="num"><Tip text="Useful share among the top five items.">Top 5</Tip></th></tr></thead>
              <tbody>{[...q.briefings].reverse().map((b) => (
                <tr key={b.id} {...link(`/digests/${b.id}`)}>
                  <td><span style={{ fontWeight: 600 }}>{b.title}</span>{b.kind !== "scheduled" && <span className="kind-tag">{b.kind === "manual" ? "manual run" : b.kind}</span>}{b.cadence === "monthly" && <Tip text="A monthly report repeats daily items, so its labels are not counted again in the totals."><span className="kind-tag monthly">monthly</span></Tip>}</td>
                  <td className="num"><span className="q-progress"><i style={{ width: `${(b.labelled / Math.max(1, b.items)) * 100}%` }} /></span> {b.labelled}/{b.items}</td>
                  {LABELS.map((l) => <td key={l} className="num">{b[l] || ""}</td>)}
                  <td className="num"><b>{b.labelled >= MIN_LABELS ? pct(b.precision) : <span className="faint">–</span>}</b></td>
                  <td className="num">{b.labelled >= MIN_LABELS ? pct(b.p_at_5) : <span className="faint">–</span>}</td>
                </tr>
              ))}</tbody>
            </table></div>
          </div>

          <div className="grid-2">
            <div className="card">
              <div className="card-head"><h3>By section</h3><Tip text="Which part of the briefing works: holdings news, macro, opportunities or watching.">what this shows</Tip></div>
              <table><tbody>{Object.entries(q.sections).filter(([, r]) => r.items).map(([k, r]) => (
                <tr key={k}><td>{SECTION[k] ?? k}</td><td className="num small muted">{r.labelled}/{r.items} labelled</td><td className="num"><b>{r.labelled >= MIN_LABELS ? pct(r.precision) : "–"}</b></td></tr>
              ))}</tbody></table>
            </div>
            <div className="card">
              <div className="card-head"><h3>By person</h3><Tip text="Labels are signed with the name in the top bar. Large differences between people are worth discussing in the club.">why it matters</Tip></div>
              {Object.keys(q.people).length === 0 ? <div className="empty small">No labels yet.</div> : (
                <table><tbody>{Object.entries(q.people).map(([k, r]) => (
                  <tr key={k}><td>{k}</td><td className="num small muted">{r.labelled} labels</td><td className="num"><b>{pct(r.precision)}</b> useful</td></tr>
                ))}</tbody></table>
              )}
            </div>
          </div>
        </>
      )}

      {q.missed.length > 0 && (
        <div className="card">
          <div className="card-head"><h3>Missed events reported</h3><span className="small faint">latest {q.missed.length}</span></div>
          <table><tbody>{q.missed.map((m, i) => (
            <tr key={i} {...link(m.url, { external: true })}><td className="doc-title" style={{ wordBreak: "break-all" }}>{m.url}</td><td className="small muted">{m.by}</td><td className="small muted">{fmt(m.at)}</td></tr>
          ))}</tbody></table>
        </div>
      )}
    </>
  );
}
