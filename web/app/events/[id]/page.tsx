"use client";
import Link from "next/link";
import { use, useEffect, useState } from "react";
import { api, fmt } from "@/lib/api";
import { Badge, HINTS, Loading, PageHead, Score, Tip, Toast } from "@/lib/ui";
import { useBoxLink } from "@/lib/nav";

type Ev = {
  event: { id: number; title: string; type: string; status: string; documents: number; independent_sources: number; primary_source: boolean; best_tier: number; first_reported_at: string };
  entities: { slug: string; name: string; kind: string; role: string }[];
  documents: { id: number; title: string; url: string; publisher: string | null; role_of_publisher: string | null; tier: number | null; link_role: string; linked_by: string; similarity: number | null; needs_review: boolean; published_at: string | null; flags: string | null }[];
  facts: { id: number; statement: string; status: string; reason: string; value: number | null; unit: string | null; claims: { id: number; quote: string; extractor: string }[] }[];
  interpretation: { what_happened: string; why_it_matters: string | null; uncertainty: string | null; method: string; cited_fact_ids: number[] } | null;
  implications: { entity: string; slug: string; direction: string; path_weight: number; path: { channel: string; weight: number }[] }[];
  scores: { overall: number; passed_gates: boolean; section: string; dimensions: Record<string, number>; explanation: Record<string, unknown> }[];
};

const DIMS: Record<string, string> = {
  relevance: "How directly it concerns a holding: the strength of the exposure path.",
  materiality: "How much it could move value: event type, size and how widely it is covered.",
  novelty: "Whether it is new, rather than a repeat of something already reported.",
  evidence_quality: "How well the facts are verified: confirmed and well-sourced facts score higher.",
  source_credibility: "The reliability tier of the best publisher in the event.",
  urgency: "How time-sensitive it is.",
  momentum: "Whether coverage is accelerating.",
  confirmation: "Independent publishers confirming it, capped at 1.",
};
const ROLE: Record<string, string> = {
  primary: "The original source: the company, regulator or central bank itself.",
  independent: "A separate report by another publisher. Counts toward confirmation.",
  syndicated_copy: "A copy of the same wire report. Adds no independent confirmation.",
};

export default function EventPage({ params }: { params: Promise<{ id: string }> }) {
  const { id } = use(params);
  const [e, setE] = useState<Ev | null>(null);
  const [err, setErr] = useState("");
  const [allDocs, setAllDocs] = useState(false);
  const link = useBoxLink();
  useEffect(() => { api<Ev>(`/api/events/${id}`).then(setE).catch((x) => setErr(String(x))); }, [id]);
  if (!e) return err ? <Toast msg={err} /> : <Loading rows={6} />;
  const s = e.scores[0];
  const factNo = new Map(e.facts.map((f, i) => [f.id, i + 1]));
  const copies = e.documents.filter((d) => d.link_role === "syndicated_copy");
  const docs = allDocs ? e.documents : e.documents.filter((d) => d.link_role !== "syndicated_copy");
  return (
    <>
      <PageHead
        back="/digests" crumbs={<><Link href="/digests">Briefings</Link> / event #{e.event.id}</>}
        title={e.event.title}
        sub={<span className="row" style={{ gap: 8 }}>
          <Badge value={e.event.type} label={e.event.type.split(".").slice(1).join(" ").replace(/_/g, " ")} />
          <span className="small muted">{e.event.documents} documents · {e.event.independent_sources} independent sources · first reported {fmt(e.event.first_reported_at)}</span>
          {e.event.primary_source && <Badge value="ok" label="primary source" dot />}
        </span>}
      />
      <div className="chips" style={{ marginBottom: 16 }}>{e.entities.map((x) => <span className="badge" key={x.slug}>{x.name} <span className="faint">{x.kind}</span></span>)}</div>

      <div className="grid-2">
        <div>
          {e.interpretation && (
            <div className="card">
              <div className="card-head"><h3>Interpretation</h3><span className="small faint">{e.interpretation.method === "llm" ? "Written by the AI model, checked against the facts" : "Written from a template"}{e.interpretation.cited_fact_ids.length > 0 && ` · based on fact ${e.interpretation.cited_fact_ids.map((f) => factNo.get(f) ?? "?").join(", ")}`}</span></div>
              <div className="serif" style={{ fontSize: 21, lineHeight: 1.35, fontWeight: 500 }}>{e.interpretation.what_happened}</div>
              {e.interpretation.why_it_matters && <p style={{ color: "var(--fg-2)", margin: "10px 0 0" }}><span className="faint">Why it may matter: </span>{e.interpretation.why_it_matters}</p>}
              {e.interpretation.uncertainty && <p className="small muted" style={{ margin: "8px 0 0" }}>Uncertainty: {e.interpretation.uncertainty}</p>}
            </div>
          )}
          <div className="card">
            <div className="card-head"><h3>Facts and the quoted claims behind them</h3><Tip text="Each fact rests on quotes copied word for word from stored documents. Code checks every quote against the source text.">how facts work</Tip></div>
            {e.facts.length === 0 && <div className="empty small">No facts built for this event (it did not pass the relevance gate).</div>}
            {e.facts.map((f) => (
              <div className="fact" key={f.id}>
                <div className="row" style={{ gap: 8 }}>
                  <span className="fact-no">Fact {factNo.get(f.id)}</span>
                  <Badge value={f.status} dot />
                  {f.value !== null && <span className="badge">{f.value.toLocaleString()} {f.unit}</span>}
                  <span className="small faint">{f.reason}</span>
                </div>
                <div style={{ marginTop: 6 }}>{f.statement}</div>
                {f.claims.slice(0, 3).map((c) => <div key={c.id} className="quote">“{c.quote}” <span className="faint small">· {c.extractor}</span></div>)}
                {f.claims.length > 3 && <div className="small faint" style={{ marginTop: 6 }}>+ {f.claims.length - 3} more claims</div>}
              </div>
            ))}
          </div>
        </div>
        <div>
          {s && (
            <div className="card">
              <div className="card-head"><h3>Score</h3><span className="row" style={{ gap: 8 }}><Tip text={HINTS[s.section as keyof typeof HINTS] ?? s.section}><Badge value={s.section} /></Tip><Tip text="Minimum bars on relevance, evidence and materiality. An event that fails one is left out whatever its overall score."><Badge value={s.passed_gates ? "ok" : "failed"} label={s.passed_gates ? "minimum bars met" : "minimum bars not met"} dot /></Tip></span></div>
              <div style={{ marginBottom: 14 }}><Score value={s.overall} /></div>
              <div className="dims">{Object.entries(s.dimensions).map(([k, v]) => (
                <div className="dim" key={k}><span className="muted"><Tip text={DIMS[k] ?? k}>{k.replace("_", " ")}</Tip></span><span className="bar"><i style={{ width: `${Math.min(1, v) * 100}%` }} /></span><span className="val">{v.toFixed(2)}</span></div>
              ))}</div>
              <div className="small muted" style={{ marginTop: 12, display: "grid", gap: 4 }}>
                {s.explanation.relevance ? <span><b>Relevance.</b> {String(s.explanation.relevance)}</span> : null}
                <span><b>Materiality.</b> {String(s.explanation.materiality ?? "")}</span>
                <span><b>Evidence.</b> {String(s.explanation.evidence ?? "")}</span>
              </div>
            </div>
          )}
          <div className="card">
            <div className="card-head"><h3>Portfolio impact</h3><Tip text="How the event reaches each holding. Each step is a known exposure with a strength from 0 to 1 (for example a share of revenue); the overall strength multiplies the steps and fades with each extra step.">reading the paths</Tip></div>
            {e.implications.length === 0 && <div className="empty small">No exposure path to a holding.</div>}
            <div style={{ display: "grid", gap: 12 }}>{e.implications.sort((a, b) => b.path_weight - a.path_weight).map((i, n) => (
              <div key={n} {...link(`/companies/${i.slug}`)} className="impact-row box-link">
                <div className="row" style={{ justifyContent: "space-between" }}><span style={{ fontWeight: 600 }}>{i.entity}</span><span className="row" style={{ gap: 6 }}><Badge value={i.direction} /><Tip text="Overall strength of the path, from 0 to 1."><span className="small mono muted">{i.path_weight.toFixed(2)}</span></Tip></span></div>
                <div className="path" style={{ marginTop: 6 }}>
                  {i.path.length === 0 ? <span className="hop">directly about it</span> : i.path.map((p, k) => <span key={k} className="row" style={{ gap: 6 }}>{k > 0 && <span className="arrow">→</span>}<span className="hop">{p.channel.replace("_", " ")} {p.weight}</span></span>)}
                </div>
              </div>
            ))}</div>
          </div>
        </div>
      </div>

      <div className="card">
        <div className="card-head"><h3>Source documents</h3>{copies.length > 0 && <button className="ghost" onClick={() => setAllDocs(!allDocs)}>{allDocs ? "Hide copies" : `Show ${copies.length} syndicated cop${copies.length === 1 ? "y" : "ies"}`}</button>}</div>
        <div className="table-wrap"><table>
          <thead><tr><th>Headline</th><th><Tip text="Tier 1 is the most reliable (official sources, major wires), tier 5 unknown. Screening sources are used to discover news but are never linked.">Publisher</Tip></th><th>Role in event</th><th>Published</th></tr></thead>
          <tbody>{docs.map((d) => (
            <tr key={d.id} {...link(d.url, { external: true })} title="Open the source in a new tab">
              <td style={{ maxWidth: 520 }}><span className="doc-title">{d.title}</span>{d.needs_review && <> <Badge value="warn" label="review link" /></>}{d.flags && <div className="small faint">{d.flags}</div>}</td>
              <td><div>{d.publisher}</div><div className="small faint">{d.role_of_publisher} · tier {d.tier}</div></td>
              <td><Tip text={ROLE[d.link_role] ?? d.link_role}><Badge value={d.link_role === "primary" ? "ok" : d.link_role === "syndicated_copy" ? "warn" : "info"} label={d.link_role.replace("_", " ")} /></Tip>{d.similarity !== null && <div className="small faint">{Math.round(d.similarity * 100)}% similar</div>}</td>
              <td className="small muted">{fmt(d.published_at)}</td>
            </tr>
          ))}</tbody>
        </table></div>
      </div>
    </>
  );
}
