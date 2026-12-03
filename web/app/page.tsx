"use client";
import Link from "next/link";
import { useEffect, useRef, useState } from "react";
import { api, fmt } from "@/lib/api";
import { Badge, Loading, Stat, Tip, Toast } from "@/lib/ui";
import { useBoxLink } from "@/lib/nav";

type Overview = { documents_24h: number; events_open: number; digests: number; llm_calls_24h: number; llm_cost_usd_24h: number; active_profile: number | null };
type Src = { slug: string; name: string; enabled: boolean; schedule_minutes: number; last_fetch_at: string | null; last_status: string | null; last_new: number | null; last_errors: string[]; documents_7d: number };
type DigestRow = { id: number; title: string; kind: string; status: string; day_kind: string; created_at: string; stats: Record<string, unknown> };
type Run = { id: number; task: string; status: string; started_at: string; finished_at: string | null; error: string | null; result: { digest_id?: number } | null };
type Step = { key: string; label: string; done: boolean; hint: string };
type Setup = { steps: Step[]; done: boolean; missed: { day: string; at: string }[]; next: { at: string; local: string; timezone: string; cadence: string; auto_send: boolean } | null };

const TASKS: Record<string, string> = { research_run: "Research run (manual)", digest: "Scheduled briefing", ingest: "Source collection", ingest_due: "Source collection" };
const DAY = 24 * 3600 * 1000;
const STEP_PAGE: Record<string, string> = { recipients: "/subscriptions", email: "/subscriptions", weights: "/watchlists", briefing: "/digests" };

export default function Home() {
  const [ov, setOv] = useState<Overview | null>(null);
  const [srcs, setSrcs] = useState<Src[]>([]);
  const [digests, setDigests] = useState<DigestRow[]>([]);
  const [runs, setRuns] = useState<Run[]>([]);
  const [setup, setSetup] = useState<Setup | null>(null);
  const [msg, setMsg] = useState("");
  const link = useBoxLink();
  const [queuedAt, setQueuedAt] = useState<number | null>(null);
  const poll = useRef<ReturnType<typeof setInterval> | null>(null);

  const loadRuns = () => api<Run[]>("/api/runs").then(setRuns).catch(() => {});
  useEffect(() => {
    api<Overview>("/api/overview").then(setOv).catch((e) => setMsg(`API not reachable: ${e}`));
    api<Src[]>("/api/sources").then(setSrcs).catch(() => {});
    api<DigestRow[]>("/api/digests").then((d) => setDigests(d.filter((x) => x.kind === "scheduled" && x.status !== "preview").slice(0, 5))).catch(() => {});
    api<Setup>("/api/setup").then(setSetup).catch(() => {});
    loadRuns();
    return () => { if (poll.current) clearInterval(poll.current); };
  }, []);

  // A manual run: find its job row once the worker picks it up, and follow it to the end.
  const mine = queuedAt ? runs.find((r) => r.task === "research_run" && new Date(r.started_at).getTime() >= queuedAt - 5000) : undefined;
  const running = queuedAt !== null && (!mine || mine.status === "running");
  useEffect(() => {
    if (mine && mine.status !== "running" && poll.current) {
      clearInterval(poll.current); poll.current = null;
      setMsg(mine.status === "succeeded" ? "Research run finished. The new preview briefing is under Briefings (switch on “Show test runs”)." : `Research run ${mine.status}: ${mine.error ?? "see Job runs"}`);
      setQueuedAt(null);
    }
  }, [mine]);
  const run = async () => {
    try {
      await api<{ task_id: string }>("/api/runs", { method: "POST", body: JSON.stringify({ hours: 24, ingest: true }) });
      setQueuedAt(Date.now()); setMsg("");
      poll.current = setInterval(loadRuns, 5000);
    } catch (e) { setMsg(String(e)); }
  };

  const recentRuns = runs.filter((r) => !r.task.startsWith("core.")).filter((r) => r.status !== "failed" || Date.now() - new Date(r.started_at).getTime() < DAY).slice(0, 6);
  const hiddenFails = runs.slice(0, 50).filter((r) => r.status === "failed" && Date.now() - new Date(r.started_at).getTime() >= DAY).length;
  const next = setup?.next;

  return (
    <>
      <section className="hero">
        <div className="eyebrow" style={{ color: "rgb(235 229 215 / 70%)" }}>Bocconi Students Emerging Markets Club</div>
        <h2>Emerging-markets research, evidence first.</h2>
        <p>Filings, central banks and the news, grouped into events, checked against their sources and linked to the portfolio.</p>
        <div className="next-line">
          {next ? (
            <><b>Next briefing:</b> {next.local} <span className="tz">({next.timezone.replace(/_/g, " ")})</span> · {next.auto_send ? "sends automatically (full auto)" : "waits for someone to approve it"}</>
          ) : setup ? <><b>No briefing scheduled:</b> add an active recipient under Recipients.</> : null}
        </div>
        <div className="row">
          <button className="primary" onClick={run} disabled={running}>{running ? (mine ? "Running…" : "Starting…") : "Run research now"}</button>
          <Link href="/digests" style={{ color: "#ebe5d7" }}>Latest briefings →</Link>
        </div>
        <p className="hero-note">Run research now collects the latest from every source and builds a preview briefing in a few minutes. Previews are never emailed.</p>
      </section>
      <Toast msg={msg} />

      {setup && setup.missed.length > 0 && (
        <div {...link("/digests")} className="card missed box-link">
          <div className="card-head"><h3>Missed briefings</h3><span className="small muted">last 7 days</span></div>
          <p>No briefing was built for <b>{setup.missed.map((m) => m.day).join(", ")}</b>. The background worker was not running at the scheduled time ({setup.missed[0].at}): the computer was asleep or Docker was stopped. Missed days are not rebuilt, because their news is stale by then.</p>
          <p className="small muted">To avoid this, keep Docker running at send time, or move the engine to an always-on machine. Run research now builds a preview of the last 24 hours.</p>
        </div>
      )}

      {setup && !setup.done && (
        <div className="card setup">
          <div className="card-head"><h3>Finish setting up</h3><span className="small muted">{setup.steps.filter((s) => s.done).length} of {setup.steps.length} done</span></div>
          <ol>{setup.steps.map((s) => (
            <li key={s.key} {...link(s.done ? null : STEP_PAGE[s.key])} className={`${s.done ? "done" : ""} ${!s.done && STEP_PAGE[s.key] ? "box-link" : ""}`}>
              <span className="check" aria-hidden>{s.done ? "✓" : ""}</span>
              <div><b>{s.label}</b>{!s.done && <p>{s.hint}</p>}</div>
            </li>
          ))}</ol>
        </div>
      )}

      {ov ? (
        <div className="stats">
          <Stat value={ov.documents_24h.toLocaleString()} label="Articles and filings, 24h" hint="Documents collected from all sources in the last 24 hours, before grouping." />
          <Stat value={ov.events_open.toLocaleString()} label="Open events" hint="Events still being followed. Many articles about one development form one event; events close when coverage stops." />
          <Stat href="/digests" value={ov.digests} label="Briefings built" hint="All briefings, including test runs (previews and replays)." />
          <Stat value={ov.llm_calls_24h} label="AI model calls, 24h" hint="Calls to the language model that extracts claims and writes the 'why it may matter' notes. It only runs while a briefing is built." />
          <Stat value={`$${ov.llm_cost_usd_24h.toFixed(2)}`} label="AI cost, 24h" hint="The model runs locally through Ollama, so it is free. A hosted model would show its cost here." />
          <Stat value={ov.active_profile ? `v${ov.active_profile}` : "–"} label="Scoring rules" hint="The active version of the scoring profile: weights and thresholds that decide what makes the briefing. Changed only on purpose, never automatically." />
        </div>
      ) : !msg && <Loading rows={2} />}

      <div className="grid-2">
        <div className="card">
          <div className="card-head"><h3>Sources</h3><span className="small faint">Collected automatically on the schedule shown</span></div>
          <div className="table-wrap"><table>
            <thead><tr>
              <th>Source</th><th>Last fetch</th><th>Status</th>
              <th className="num"><Tip text="New documents found on the most recent fetch.">New</Tip></th>
              <th className="num"><Tip text="Documents from this source in the last 7 days. Zero usually means the source stopped working quietly.">Last 7 days</Tip></th>
            </tr></thead>
            <tbody>{srcs.map((s) => (
              <tr key={s.slug}>
                <td><div style={{ fontWeight: 600 }}>{s.name}</div><div className="small faint">every {s.schedule_minutes} min</div>{s.last_errors.length > 0 && <div className="small err">{s.last_errors[0]}</div>}</td>
                <td className="small muted">{fmt(s.last_fetch_at) || "never"}</td>
                <td>{s.last_status ? <Badge value={s.last_status} dot /> : <Badge value="never" />}</td>
                <td className="num">{s.last_new ?? "–"}</td>
                <td className="num" style={{ color: s.documents_7d === 0 ? "var(--bad)" : undefined }}>{s.documents_7d}</td>
              </tr>
            ))}</tbody>
          </table></div>
        </div>
        <div>
          <div className="card">
            <div className="card-head"><h3>Recent briefings</h3><Link href="/digests" className="small">All briefings →</Link></div>
            {digests.length === 0 ? <div className="empty">No scheduled briefings yet. Run research now to build a preview.</div> : (
              <div style={{ display: "grid", gap: 10 }}>{digests.map((d) => (
                <Link key={d.id} href={`/digests/${d.id}`} className="item" style={{ gridTemplateColumns: "minmax(0,1fr) auto", textDecoration: "none" }}>
                  <div><div className="title">{d.title}</div><div className="meta">{String(d.stats.selected ?? 0)} items from {String(d.stats.events ?? "?")} events</div></div>
                  <div className="side"><Badge value={d.status} dot /></div>
                </Link>
              ))}</div>
            )}
          </div>
          <div className="card">
            <div className="card-head"><h3>Job runs</h3><span className="small faint">What the background worker did</span></div>
            {recentRuns.length === 0 ? <div className="empty small">No jobs recorded yet.</div> : (
              <div className="table-wrap"><table><tbody>{recentRuns.map((r) => (
                <tr key={r.id} {...link(r.result?.digest_id ? `/digests/${r.result.digest_id}` : null)}>
                  <td><div>{TASKS[r.task] ?? r.task.replace(/_/g, " ")}</div>{r.status === "failed" && r.error && <div className="small err run-err" title={r.error}>{r.error}</div>}</td>
                  <td><Badge value={r.status} dot /></td>
                  <td className="small muted">{fmt(r.started_at)}</td>
                </tr>
              ))}</tbody></table></div>
            )}
            {hiddenFails > 0 && <p className="small faint" style={{ margin: "10px 0 0" }}>{hiddenFails} older failure{hiddenFails === 1 ? "" : "s"} hidden (more than a day old).</p>}
          </div>
        </div>
      </div>
    </>
  );
}
