"use client";
import Link from "next/link";
import { use, useEffect, useState } from "react";
import { API, api, publisherLabel } from "@/lib/api";
import { Badge, HINTS, Loading, PageHead, Score, Stat, Tip, Toast } from "@/lib/ui";
import { askWho, useWho } from "@/lib/who";
import { useBoxLink } from "@/lib/nav";

type Link_ = { url: string; publisher: string; domain: string; role: string };
type Item = {
  id: number; event_id: number; section: string; rank: number; score: Record<string, number>; label: string | null; labelled_by: string | null;
  content: { what_happened: string; why_it_matters?: string; badge: string; fact_status?: string; links: Link_[]; holders?: string[]; event_type?: string; sources?: number; related?: { title: string }[]; interpretation_method?: string };
};
type D = { id: number; subject: string; title: string; kind: string; cadence: string; status: string; day_kind: string; stats: Record<string, unknown>; approved_by: string | null; items: Item[]; deliveries: { recipient_id: number; status: string; transport: string }[] };
const LABELS = ["useful", "irrelevant", "duplicate", "misinterpreted"] as const;
const LABEL_HINT: Record<(typeof LABELS)[number], string> = {
  useful: "Worth a reader's time and explained correctly. Also use it when it matters but should rank lower.",
  irrelevant: "Should not be here at all: too weak a link to the portfolio, or not material.",
  duplicate: "The same event as another one here, or one already sent in an earlier briefing.",
  misinterpreted: "Right event, but the explanation, the holding or the direction (+/−) is wrong.",
};

export default function DigestPage({ params }: { params: Promise<{ id: string }> }) {
  const { id } = use(params);
  const [d, setD] = useState<D | null>(null);
  const who = useWho();
  const link = useBoxLink();
  const [saved, setSaved] = useState<number | null>(null);
  const [msg, setMsg] = useState("");
  const [labelled, setLabelled] = useState<Record<number, string>>({});
  const [missed, setMissed] = useState("");
  const [tab, setTab] = useState<"items" | "email" | "post">("items");
  const [post, setPost] = useState("");
  const [copied, setCopied] = useState(false);
  useEffect(() => {
    if (tab !== "post" || post) return;
    fetch(`/api/digests/${id}/post`, { credentials: "same-origin" }).then((r) => r.text()).then(setPost).catch(() => setPost("Could not build the post."));
  }, [tab, id, post]);
  const load = () => api<D>(`/api/digests/${id}`).then((x) => {
    setD(x);
    setLabelled(Object.fromEntries(x.items.filter((i) => i.label).map((i) => [i.id, i.label as string])));
  }).catch((e) => setMsg(String(e)));
  useEffect(() => { load(); }, [id]);
  const act = async (path: string, body?: object, done?: string) => {
    try { await api(path, { method: "POST", body: JSON.stringify(body ?? {}) }); setMsg(done ?? "Done"); load(); } catch (e) { setMsg(String(e)); }
  };
  const label = async (it: Item, l: string) => {
    if (!who) { askWho("Labels are signed so the evaluation knows who made them. Which name should they carry?"); return; }
    try {
      await api("/api/feedback", { method: "POST", body: JSON.stringify({ event_id: it.event_id, digest_item_id: it.id, label: l, by: who }) });
      setLabelled({ ...labelled, [it.id]: l });
      setSaved(it.id); setTimeout(() => setSaved((x) => (x === it.id ? null : x)), 1800);
    } catch (e) { setMsg(String(e)); }
  };
  if (!d) return msg ? <Toast msg={msg} /> : <Loading rows={6} />;
  const s = d.stats;
  const done = Object.keys(labelled).length;
  return (
    <>
      <PageHead
        back="/digests" crumbs={<><Link href="/digests">Briefings</Link> / #{d.id}</>}
        title={<>{d.title}{d.kind !== "scheduled" && <span className="kind-tag big">{d.kind === "manual" ? "manual run" : "replay"}</span>}</>}
        sub={<span className="row" style={{ gap: 8 }}><Badge value={d.status} dot /><Tip text={HINTS.day}><Badge value={d.day_kind} label={`${d.day_kind} day`} /></Tip>{d.approved_by && <span className="small muted">approved by {d.approved_by}</span>}<span className="small muted">Written by: {s.llm ? `local AI model (${String(s.llm)})` : "templates, no AI model"}</span></span>}
      />
      <div className="stats">
        <Stat value={String(s.documents ?? "–")} label="Articles and filings" hint="Everything collected during this briefing's time window." />
        <Stat value={String(s.events ?? "–")} label="Events" hint="The documents grouped into distinct developments. Copies of one story become one event." />
        <Stat value={String(s.above_threshold ?? "–")} label="Passed the bar" hint="Events whose score cleared the inclusion threshold of the scoring rules." />
        <Stat value={String(s.selected ?? "–")} label="In this briefing" hint="What made the cut after folding related events into one item and capping the length." />
        <Stat value={`${String(s.llm_claims ?? 0)} / ${String(s.llm_claims_rejected ?? 0)}`} label="AI quotes kept / rejected" hint="The AI model proposes quotes from source documents. Any quote that is not word for word in the stored text is rejected by code." />
      </div>

      <div className="card">
        <div className="row" style={{ justifyContent: "space-between" }}>
          <div className="seg">
            <button className={tab === "items" ? "on" : ""} onClick={() => setTab("items")}>Review</button>
            <button className={tab === "email" ? "on" : ""} onClick={() => setTab("email")}>Email</button>
            <button className={tab === "post" ? "on" : ""} onClick={() => setTab("post")}>Channel post</button>
          </div>
          <div className="row signoff">
            {d.status === "assembled" && <><span className="small muted">Step 1 of 2: read it, then approve.</span><button className="primary" onClick={() => who ? act(`/api/digests/${id}/approve`, { by: who }, "Approved. Step 2: send it.") : askWho("Approvals are signed. Which name should this one carry?")}>Approve as {who || "…"}</button></>}
            {d.status === "approved" && <><span className="small muted">Step 2 of 2: send to every active recipient.</span><button className="primary" onClick={() => act(`/api/digests/${id}/send`, {}, "Sent to the active recipients (or saved to the outbox if email is not set up).")}>Send now</button></>}
            {d.status === "preview" && <span className="small muted">Test run: read and label it. Only scheduled briefings are approved and sent.</span>}
            {d.status === "expired" && <span className="small muted">Expired unsent: briefings older than 36 hours are not sent. You can still read and label it.</span>}
            {d.status === "sent" && <span className="small muted">Sent to {d.deliveries.filter((x) => x.status === "sent").length} recipient(s){d.approved_by ? `, approved by ${d.approved_by}` : ""}.</span>}
          </div>
        </div>
        {msg && <div style={{ marginTop: 12 }}><Toast msg={msg} /></div>}
      </div>

      {d.kind === "scheduled" && d.status !== "preview" && typeof s.coverage === "number" && (s.coverage as number) < 0.5 && (
        <div className="card missed">
          <p style={{ margin: 0 }}><b>Partial coverage.</b> Sources were collected in only {Math.round((s.coverage as number) * 100)}% of this briefing&apos;s hours, because the engine was off for the rest. A short or empty briefing here does not mean a quiet day for the portfolio.</p>
        </div>
      )}

      {tab === "items" && <PortfolioPanel stats={s} monthly={d.cadence === "monthly"} />}

      {tab === "post" ? (
        <div className="card">
          <div className="card-head">
            <h3>Post for the BSEMC channel</h3>
            <button onClick={async () => { try { await navigator.clipboard.writeText(post); setCopied(true); setTimeout(() => setCopied(false), 1800); } catch { /* clipboard blocked */ } }}>{copied ? "✓ Copied" : "Copy text"}</button>
          </div>
          <p className="small muted" style={{ marginTop: 0 }}>Plain text built only from this briefing&apos;s verified content. Paste it into LinkedIn, Telegram, WhatsApp or a newsletter once the briefing is approved.</p>
          <textarea className="post-box" readOnly value={post || "Building…"} />
        </div>
      ) : tab === "items" ? (
        <div className="card">
          <div className="card-head">
            <h3>Events</h3>
            <span className="small muted">{done} of {d.items.length} labelled</span>
          </div>
          <details className="label-guide">
            <summary>How to label</summary>
            <div className="label-guide-body">
              <p>Ask of each event: <b>would a club member want this in their morning email?</b> Label every event, not only the bad ones; unlabelled events make the quality numbers misleading.</p>
              <dl>
                {LABELS.map((l) => <div key={l}><dt><span className={`label-chip on-${l}`}>{l}</span></dt><dd>{LABEL_HINT[l]}</dd></div>)}
                <div><dt><span className="label-chip">missed</span></dt><dd>An important event that is not here: paste its link in the box under the list.</dd></div>
              </dl>
              <p className="small muted">Label the event, not the writing: use misinterpreted only when the explanation or the holding is wrong. Labels never change scoring by themselves; the club reviews them under Briefings, Quality, and changes one thing at a time.</p>
            </div>
          </details>
          <div className="items">
            {d.items.map((it) => (
              <div key={it.id} {...link(`/events/${it.event_id}`)} className="item box-link" title="Open the evidence for this item">
                <div className="rank">{it.rank}</div>
                <div style={{ minWidth: 0 }}>
                  <div className="title">{it.content.what_happened}</div>
                  {it.content.why_it_matters && <div className="why"><b>Why it may matter · </b>{it.content.why_it_matters}</div>}
                  <div className="meta">
                    <Tip text={HINTS[it.section as keyof typeof HINTS] ?? it.section}><Badge value={it.section} /></Tip>
                    <Badge value={it.content.fact_status ?? "unverified"} label={it.content.badge} dot />
                    {it.content.event_type && <span>{it.content.event_type}</span>}
                    {it.content.sources !== undefined && <span>· <Tip text={HINTS.sources}>{it.content.sources} independent source{it.content.sources === 1 ? "" : "s"}</Tip></span>}
                    {it.content.related && it.content.related.length > 0 && <span>· <Tip text={HINTS.thread}>{it.content.related.length + 1} related events</Tip></span>}
                    {(it.content.holders ?? []).length > 0 && <span>· <Tip text={HINTS.direction}>{it.content.holders!.join(", ")}</Tip></span>}
                  </div>
                  <div className="meta">
                    {it.content.links.map((l) => <a key={l.url} href={l.url} target="_blank" rel="noreferrer">{publisherLabel(l.publisher, l.domain)}{l.role === "primary" ? " (primary)" : ""}</a>)}
                  </div>
                </div>
                <div className="side">
                  <Score value={it.score.overall ?? 0} />
                  <div className="seg">{LABELS.map((l) => <button key={l} onClick={() => label(it, l)} className={`tip ${labelled[it.id] === l ? `on-${l}` : ""}`} data-tip={LABEL_HINT[l]}>{l}</button>)}</div>
                  <span className={`saved ${saved === it.id ? "on" : ""}`} aria-live="polite">{saved === it.id ? "✓ Saved" : ""}</span>
                </div>
              </div>
            ))}
            {d.items.length === 0 && <div className="empty">Quiet period: nothing passed the thresholds. No filler was added.</div>}
          </div>
          <div className="row" style={{ marginTop: 16 }}>
            <input style={{ flex: "1 1 320px" }} placeholder="Missed an important event? Paste its link (it counts toward recall on the Quality page)" value={missed} onChange={(e) => setMissed(e.target.value)} />
            <button disabled={!missed} onClick={async () => { if (!who) { askWho(); return; } try { await api("/api/feedback", { method: "POST", body: JSON.stringify({ label: "missed", url: missed, by: who }) }); setMissed(""); setMsg("Missed event recorded: it goes into the recall set."); } catch (e) { setMsg(String(e)); } }}>Report missed</button>
          </div>
        </div>
      ) : (
        <div className="preview-frame">
          <div className="bar-top"><i /><i /><i /><span style={{ marginLeft: 8 }}>{d.subject}</span></div>
          <iframe title="briefing email" src={`${API}/api/digests/${id}/html`} />
        </div>
      )}
    </>
  );
}

type PerfRow = { name: string; code: string; last_day: string | null; day: number | null; week: number | null; month: number | null; year: number | null };
type Perf = { as_of: string | null; weighting: string; holdings: PerfRow[]; portfolio: Record<string, number | null>; benchmark: PerfRow | null };

function Pct({ v, strong }: { v: number | null | undefined; strong?: boolean }) {
  if (v === null || v === undefined) return <span className="faint">–</span>;
  return <span className={`pct ${v >= 0 ? "up" : "down"} ${strong ? "strong" : ""}`}>{v >= 0 ? "+" : ""}{v.toFixed(1)}%</span>;
}

function PortfolioPanel({ stats, monthly }: { stats: Record<string, unknown>; monthly: boolean }) {
  const note = stats.note as { text: string; method: string } | undefined;
  const perf = stats.performance as Perf | undefined;
  if (!note?.text && !perf?.holdings?.length) return null;
  const cols = ["day", "week", "month", "year"] as const;
  return (
    <div className="grid-2">
      {note?.text && (
        <div className="card note-card">
          <div className="card-head"><h3>For the portfolio</h3><Tip text={note.method === "llm" ? "Written by the AI model from the figures and items below, then checked by code: every number must appear in the inputs, and recommendation words are rejected." : "Written from a template (no AI model, or its draft failed the checks)."}>{note.method === "llm" ? "AI-written, checked" : "template"}</Tip></div>
          <p className="note-text">{note.text}</p>
        </div>
      )}
      {perf?.holdings?.length ? (
        <div className="card">
          <div className="card-head"><h3>Performance{perf.as_of ? ` to ${perf.as_of}` : ""}</h3><Tip text={`Portfolio line uses ${perf.weighting}. Returns are in each listing's own currency, from free price data that may lag.`}>how it is measured</Tip></div>
          <div className="table-wrap"><table className="perf">
            <thead><tr><th /><th className="num"><Tip text="The last trading session.">1D</Tip></th><th className="num"><Tip text="The last seven days.">7D</Tip></th><th className="num"><Tip text="Month to date.">MTD</Tip></th><th className="num"><Tip text="Year to date.">YTD</Tip></th></tr></thead>
            <tbody>
              <tr className="pf"><td>Portfolio</td>{cols.map((c) => <td key={c} className="num"><Pct v={perf.portfolio[c]} strong={monthly ? c === "month" : c === "day"} /></td>)}</tr>
              {perf.benchmark && <tr className="bm"><td>{perf.benchmark.code} benchmark</td>{cols.map((c) => <td key={c} className="num"><Pct v={perf.benchmark?.[c]} /></td>)}</tr>}
              {perf.holdings.map((h) => <tr key={h.code}><td>{h.name}{!h.last_day ? <span className="small faint"> · no price data</span> : perf.as_of && h.last_day < perf.as_of ? <span className="small faint"> · as of {h.last_day.slice(5)}</span> : null}</td>{cols.map((c) => <td key={c} className="num"><Pct v={h[c]} /></td>)}</tr>)}
            </tbody>
          </table></div>
        </div>
      ) : null}
    </div>
  );
}
