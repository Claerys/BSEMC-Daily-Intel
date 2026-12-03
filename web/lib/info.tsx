"use client";
import { useEffect, useRef, useState, type JSX, type RefObject } from "react";

// "About this tool": one place that explains the product to anyone opening the admin for the first time.
// A native <dialog>: Esc closes it, focus stays inside, ::backdrop gets the blur.
export function InfoButton({ variant }: { variant: "rail" | "header" }) {
  const ref = useRef<HTMLDialogElement>(null);
  const [shown, setShown] = useState(false); // mount the content (and its live funnel) only once opened
  const [mode, setMode] = useState<View>("home");
  const open = () => { setMode("home"); setShown(true); ref.current?.showModal(); };
  const go = (m: View) => { setMode(m); ref.current?.querySelector(".info-body")?.scrollTo({ top: 0 }); };
  const active = useActiveSection(ref, shown ? mode : "home");
  const close = () => ref.current?.close();
  return (
    <>
      {variant === "rail" ? (
        <button className="rail-info" onClick={open} aria-label="About this tool" title="About this tool">
          <span className="ic"><InfoIcon /></span>About
        </button>
      ) : (
        <button className="hbtn info-head" onClick={open} aria-label="About this tool" title="About this tool"><InfoIcon /></button>
      )}
      <dialog ref={ref} className="info-modal" onClick={(e) => { if (e.target === ref.current) close(); }} aria-labelledby={`info-title-${variant}`}>
        <div className="info-body">
          <header className="info-top">
            <div>
              {mode === "home"
                ? <p className="info-kicker">About this tool</p>
                : <button className="info-kicker ab-back" onClick={() => go("home")}>← About this tool</button>}
              <h2 id={`info-title-${variant}`}>{mode === "home" ? "How BSEMC Research works" : CARDS[mode].title}</h2>
            </div>
            {mode !== "home" && <div className="ab-modes" role="tablist" aria-label="About section">
              {MODES.map((k) => <button key={k} role="tab" aria-selected={mode === k} className={mode === k ? "on" : ""} onClick={() => go(k)}>{CARDS[k].short}</button>)}
            </div>}
            <button className="hbtn" onClick={close} aria-label="Close"><svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" aria-hidden><path d="M6 6l12 12M18 6 6 18" /></svg></button>
          </header>
          {shown && (mode === "home" ? <InfoHome onMode={go} /> : <InfoContent mode={mode} onMode={go} />)}
        </div>
        {shown && mode !== "home" && (
          <nav className="ab-side" aria-label="On this page">
            <span className="ab-side-title">{CARDS[mode].short}</span>
            {TOC[mode].map(([id, t], i) => (
              <button key={id} className={active === id ? "on" : ""} onClick={() => jumpTo(ref, id)}><span>{String(i + 1).padStart(2, "0")}</span>{t}</button>
            ))}
          </nav>
        )}
      </dialog>
    </>
  );
}

function jumpTo(ref: RefObject<HTMLDialogElement | null>, id: string) {
  ref.current?.querySelector(`#ab-${id}`)?.scrollIntoView({ behavior: "smooth", block: "start" });
}

// Which section is being read: the last one whose heading has passed the top third of the modal.
function useActiveSection(ref: RefObject<HTMLDialogElement | null>, mode: View): string {
  const [active, setActive] = useState("");
  useEffect(() => {
    const body = ref.current?.querySelector<HTMLElement>(".info-body");
    if (!body || mode === "home") { setActive(""); return; }
    const update = () => {
      const line = body.getBoundingClientRect().top + body.clientHeight / 3;
      let cur = "";
      body.querySelectorAll<HTMLElement>("section[id^='ab-']").forEach((sec) => { if (sec.getBoundingClientRect().top <= line) cur = sec.id.slice(3); });
      if (body.scrollTop + body.clientHeight >= body.scrollHeight - 4) { const all = body.querySelectorAll("section[id^='ab-']"); cur = all[all.length - 1]?.id.slice(3) ?? cur; }
      setActive(cur || (TOC[mode as Mode][0]?.[0] ?? ""));
    };
    const t = setTimeout(update, 50);
    body.addEventListener("scroll", update, { passive: true });
    return () => { clearTimeout(t); body.removeEventListener("scroll", update); };
  }, [ref, mode]);
  return active;
}

function InfoIcon() {
  return <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" aria-hidden><circle cx="12" cy="12" r="9" /><path d="M12 11v5.5" /><circle cx="12" cy="7.6" r="0.6" fill="currentColor" /></svg>;
}

// ------------------------------------------------------------------ small drawn icons
type Ico = "rss" | "filing" | "bank" | "search" | "cluster" | "check" | "link" | "gauge" | "mail" | "pen" | "chat" | "tag" | "chart" | "home" | "list" | "people" | "globe" | "building" | "star" | "clock";
const ICO: Record<Ico, JSX.Element> = {
  rss: <><path d="M5 5a14 14 0 0 1 14 14M5 11a8 8 0 0 1 8 8" /><circle cx="6" cy="18" r="1.2" /></>,
  filing: <><path d="M7 3h7l4 4v14H7z" /><path d="M14 3v4h4M10 12h5M10 16h5" /></>,
  bank: <><path d="M3 9 12 4l9 5M5 10v8M9.5 10v8M14.5 10v8M19 10v8M3 20h18" /></>,
  search: <><circle cx="11" cy="11" r="6" /><path d="m20 20-4.2-4.2" /></>,
  cluster: <><circle cx="7" cy="8" r="2.5" /><circle cx="16" cy="7" r="2.5" /><circle cx="12" cy="16" r="2.5" /><path d="M9 9l2 5M14 9l-1.5 5M9.3 7.6h4.3" /></>,
  check: <><path d="M12 3l7 3v6c0 4-3 7-7 9-4-2-7-5-7-9V6z" /><path d="m9 12 2 2 4-4" /></>,
  link: <><path d="M10 14a4 4 0 0 0 5.7 0l3-3a4 4 0 0 0-5.7-5.7l-1 1" /><path d="M14 10a4 4 0 0 0-5.7 0l-3 3a4 4 0 0 0 5.7 5.7l1-1" /></>,
  gauge: <><path d="M4 16a8 8 0 1 1 16 0" /><path d="m12 16 4-5" /></>,
  mail: <><path d="M4 6h16v12H4z" /><path d="m4 7 8 6 8-6" /></>,
  pen: <><path d="M4 20h4L19 9l-4-4L4 16z" /><path d="m13 7 4 4" /></>,
  chat: <><path d="M5 5h14v10H9l-4 4z" /></>,
  tag: <><path d="M3 12V4h8l10 10-8 8z" /><circle cx="7.5" cy="8.5" r="1.3" /></>,
  chart: <><path d="M4 19h16" /><path d="M6 15l4-4 3 3 5-6" /></>,
  home: <path d="M3 10.5 12 3l9 7.5V20a1 1 0 0 1-1 1h-5v-6H9v6H4a1 1 0 0 1-1-1z" />,
  list: <><path d="M8 6h12M8 12h12M8 18h12" /><circle cx="4" cy="6" r="1" /><circle cx="4" cy="12" r="1" /><circle cx="4" cy="18" r="1" /></>,
  people: <><circle cx="9" cy="8" r="3.5" /><path d="M2.5 20c.8-3.6 3.4-5.5 6.5-5.5s5.7 1.9 6.5 5.5" /><path d="M16 4.6a3.5 3.5 0 0 1 0 6.8M18 14.7c1.8.6 3 2.4 3.5 5.3" /></>,
  globe: <><circle cx="12" cy="12" r="9" /><path d="M3 12h18M12 3c2.6 2.6 3.8 5.6 3.8 9s-1.2 6.4-3.8 9c-2.6-2.6-3.8-5.6-3.8-9S9.4 5.6 12 3z" /></>,
  building: <><path d="M5 21V5l7-2v18M12 8l7 2v11M3 21h18M8 8h1M8 12h1M8 16h1M15 13h1M15 17h1" /></>,
  star: <path d="m12 3 2.7 5.6 6.1.8-4.4 4.3 1 6.1L12 17l-5.4 2.8 1-6.1L3.2 9.4l6.1-.8z" />,
  clock: <><circle cx="12" cy="12" r="9" /><path d="M12 7v5l3 2" /></>,
};
function I({ n }: { n: Ico }) {
  return <svg className="ab-ico" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" strokeLinejoin="round" aria-hidden>{ICO[n]}</svg>;
}
function Arrow({ down }: { down?: boolean }) {
  return <span className={`ab-arrow ${down ? "down" : ""}`} aria-hidden><svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round"><path d="M5 12h14M13 6l6 6-6 6" /></svg></span>;
}

// ------------------------------------------------------------------ data for the diagrams
const SOURCES: [Ico, string, string][] = [
  ["rss", "Google News", "per holding and theme"],
  ["filing", "SEC EDGAR", "filings of US-listed holdings"],
  ["bank", "Central banks", "15, from official sites"],
  ["search", "Web search", "self-hosted SearXNG"],
];
const CHAIN: { tone: string; step: string; what: string; example: JSX.Element }[] = [
  { tone: "t-blue", step: "Document", what: "An article or filing, stored with its publisher and times", example: <>A news article: <i>“TSMC’s October sales jump on AI chip demand”</i></> },
  { tone: "t-teal", step: "Claim", what: "A quote copied word for word; code checks it is really in the text", example: <><i>“October revenue rose 59.7% from a year earlier”</i></> },
  { tone: "t-green", step: "Fact", what: "Claims that agree, with a verification status", example: <><span className="badge info dot">Well-sourced</span>: 4 independent publishers</> },
  { tone: "t-amber", step: "Interpretation", what: "“Why it may matter”, written only from the facts", example: <>Stronger AI demand supports TSMC’s revenue; the effect on Samsung is unclear.</> },
  { tone: "t-violet", step: "Implication", what: "The path to each holding, with a direction", example: <><b>TSMC</b> <span className="badge ok">+</span> directly about it</> },
];
const STATUS_FLOW = [
  { k: "assembled", tone: "warn", text: "Built at the scheduled time" },
  { k: "approved", tone: "info", text: "A person signs it off" },
  { k: "sent", tone: "ok", text: "Emailed once to each recipient" },
];
const PAGES: [Ico, string, string][] = [
  ["home", "Overview", "Is the engine healthy: next briefing, missed days, setup checklist, sources, job runs."],
  ["list", "Watchlist", "Holdings and names we watch; tickers.csv import and export; the EM universe card."],
  ["building", "Company page", "One company: what moves it, its events with evidence, and a price chart marking briefed events."],
  ["globe", "EM universe", "About 2,750 emerging-market stocks to screen; Track adds one to the watchlist."],
  ["people", "Recipients", "Who receives briefings and when; human approval or full auto."],
  ["mail", "Briefings", "Every briefing: Review (label), Email, Channel post. Quality shows how useful they are."],
];
const BADGES: [string, string, string][] = [
  ["ok", "Confirmed", "stated by the primary source itself (the company, regulator or central bank)"],
  ["info", "Well-sourced", "reported by at least two independent publishers"],
  ["warn", "Unverified", "a single source so far: a lead, not a fact"],
  ["bad", "Disputed", "sources disagree"],
];

type Funnel = { title: string; documents: number; events: number; gated: number; passed: number; selected: number; emailId?: number; subject?: string };

function useFunnel(): Funnel | null {
  const [f, setF] = useState<Funnel | null>(null);
  useEffect(() => {
    fetch("/api/digests", { credentials: "same-origin" }).then((r) => (r.ok ? r.json() : [])).then((rows: { id: number; title: string; subject: string; kind: string; status: string; cadence: string; stats: Record<string, number> }[]) => {
      const d = rows.find((x) => x.kind === "scheduled" && x.status !== "preview" && (x.stats?.documents ?? 0) > 0);
      const mail = rows.find((x) => x.kind === "scheduled" && x.cadence === "daily" && x.status !== "preview" && (x.stats?.selected ?? 0) > 0);
      if (d) setF({ title: d.title, documents: d.stats.documents, events: d.stats.events, gated: d.stats.gated ?? d.stats.events, passed: d.stats.above_threshold ?? d.stats.selected, selected: d.stats.selected, emailId: mail?.id, subject: mail?.subject });
    }).catch(() => {});
  }, []);
  return f;
}

// ------------------------------------------------------------------ diagram: what runs where
function SystemSvg() {
  const box = (x: number, y: number, w: number, h: number, t: string, s: string, cls = "") => (
    <g className={cls}><rect x={x} y={y} width={w} height={h} rx={12} className="ab-svg-stage" /><text x={x + 14} y={y + 22} className="ab-svg-t">{t}</text><text x={x + 14} y={y + 39} className="ab-svg-s">{s}</text></g>
  );
  return (
    <svg className="ab-svg" viewBox="0 0 940 340" role="img" aria-label="System map: free sources on the internet, the engine in Docker on your computer, the local AI model, the admin site and email">
      <defs><marker id="ab-arr2" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="7" markerHeight="7" orient="auto-start-reverse"><path d="M0 0 10 5 0 10z" className="ab-svg-head" /></marker></defs>
      {box(10, 130, 160, 56, "Internet", "free sources only", "t-blue")}
      <rect x={200} y={14} width={500} height={316} rx={18} className="ab-svg-zone" />
      <text x={218} y={36} className="ab-svg-phase">YOUR COMPUTER · DOCKER</text>
      {box(220, 50, 140, 56, "Scheduler", "ticks every minute", "t-amber")}
      {box(380, 50, 300, 56, "Worker", "collects, analyses, builds briefings", "t-green")}
      {box(220, 140, 140, 56, "Web search", "SearXNG", "t-blue")}
      {box(380, 140, 140, 56, "Job queue", "Redis", "t-amber")}
      {box(540, 140, 140, 56, "Database", "Postgres + vectors", "t-teal")}
      {box(380, 250, 300, 56, "API", "sign-in, admin data", "t-violet")}
      {box(740, 50, 190, 56, "Local AI model", "Ollama, on the Mac", "t-green")}
      {box(740, 140, 190, 56, "Email", "Resend, or the outbox", "t-amber")}
      {box(740, 250, 190, 56, "Admin site", "localhost:3000", "t-violet")}
      <path d="M90 130 V22 H530 V48" className="ab-svg-line" markerEnd="url(#ab-arr2)" />
      <path d="M170 170 H218" className="ab-svg-line" markerEnd="url(#ab-arr2)" />
      <path d="M290 106 V116 H440 V138" className="ab-svg-line" markerEnd="url(#ab-arr2)" />
      <path d="M470 140 V108" className="ab-svg-line" markerEnd="url(#ab-arr2)" />
      <path d="M610 106 V138" className="ab-svg-line both" markerStart="url(#ab-arr2)" markerEnd="url(#ab-arr2)" />
      <path d="M610 196 V248" className="ab-svg-line both" markerStart="url(#ab-arr2)" markerEnd="url(#ab-arr2)" />
      <path d="M680 78 H738" className="ab-svg-line both" markerStart="url(#ab-arr2)" markerEnd="url(#ab-arr2)" />
      <path d="M680 92 C 712 92, 712 168, 738 168" className="ab-svg-line" markerEnd="url(#ab-arr2)" />
      <path d="M738 278 H682" className="ab-svg-line both" markerStart="url(#ab-arr2)" markerEnd="url(#ab-arr2)" />
      <text x={705} y={70} className="ab-svg-s" textAnchor="middle">writes</text>
      <text x={828} y={226} className="ab-svg-s" textAnchor="middle">→ club inboxes</text>
    </svg>
  );
}

// ================================================================== research-mode visuals

/** The research pipeline as a flowchart (Mermaid style): nodes sized to their text on one centre line,
 * decisions as diamonds with their "no" branch to the side, live counts on the arrows. */
function FlowPipeline({ f }: { f: Funnel | null }) {
  const X = 330, SX = 640, H = 52;
  const width = (t: string, sub = "") => Math.max(170, Math.max(t.length * 8.4, sub.length * 6.5) + 44);
  const n = (k: string) => (f ? Number(k === "documents" ? f.documents : k === "events" ? f.events : k === "gated" ? f.gated : k === "passed" ? f.passed : f.selected) : null);
  const fmtN = (v: number | null, unit: string) => (v === null ? unit : `${v.toLocaleString()} ${unit}`);
  type Nd = { id: string; y: number; t: string; s: string; tone: string; x?: number; side?: boolean };
  const nodes: Nd[] = [
    { id: "n1", y: 96, t: "1 · Collect & store", s: "every source, every 30–120 minutes", tone: "t-blue" },
    { id: "n2", y: 176, t: "2 · Recognise names", s: "companies, banks, commodities, countries", tone: "t-blue" },
    { id: "n3", y: 256, t: "3 · Group into events", s: "copies collapse, same development joins", tone: "t-green" },
    { id: "n4", y: 460, t: "4 · Check evidence", s: "quotes verified → claims → facts", tone: "t-green" },
    { id: "n5", y: 540, t: "5 · Link to holdings", s: "paths up to 3 steps, strength and direction", tone: "t-amber" },
    { id: "n6", y: 620, t: "6 · Score", s: "8 weighted dimensions", tone: "t-amber" },
    { id: "n7", y: 824, t: "7 · Build the briefing", s: "sections, related events, checked write-up", tone: "t-violet" },
    { id: "n8", y: 904, t: "8 · Review & send", s: "a person signs off (or full auto at 07:30)", tone: "t-violet" },
    { id: "s1", y: 346, t: "Kept for the record", s: "not analysed", tone: "t-red", x: SX, side: true },
    { id: "s2", y: 710, t: "Visible on its event page", s: "not briefed", tone: "t-red", x: SX, side: true },
  ];
  const at = Object.fromEntries(nodes.map((d) => [d.id, d]));
  const box = (d: Nd) => { const w = width(d.t, d.s); return { x: (d.x ?? X) - w / 2, w }; };
  const diamonds = [{ id: "d1", cy: 372, t: "Reaches a holding", t2: "or a macro theme?" }, { id: "d2", cy: 736, t: "Minimum bars met", t2: "and score ≥ 0.55?" }];
  const DW = 232, DH = 96;
  const label = (x: number, y: number, text: string, hot = false) => {
    const w = text.length * 6.6 + 18;
    return <g className={`ab-fl-label ${hot ? "hot" : ""}`}><rect x={x - w / 2} y={y - 11} width={w} height={22} rx={11} /><text x={x} y={y + 4} textAnchor="middle">{text}</text></g>;
  };
  const down = (y1: number, y2: number) => <path d={`M${X} ${y1} V${y2 - 3}`} className="ab-svg-line flow" markerEnd="url(#ab-fa)" />;
  const outs: [string, number][] = [["Email to the club", 130], ["Channel post", 330], ["Labels → Quality", 530]];
  return (
    <svg className="ab-svg ab-flow" viewBox="0 0 760 1080" role="img" aria-label="Research pipeline flowchart: sources, eight stages, a relevance gate and a scoring bar, then the briefing and the learning loop back to links and scoring">
      <defs><marker id="ab-fa" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="8" markerHeight="8" orient="auto-start-reverse"><path d="M0 0 10 5 0 10z" className="ab-svg-head" /></marker></defs>
      {/* sources fan in */}
      {SOURCES.map(([, name, sub], i) => {
        const cx = 90 + i * 160, w = 146;
        return (
          <g key={name} className="t-blue">
            <rect x={cx - w / 2} y={10} width={w} height={44} rx={22} className="ab-fl-src" />
            <text x={cx} y={29} textAnchor="middle" className="ab-svg-t sm">{name}</text>
            <text x={cx} y={45} textAnchor="middle" className="ab-svg-s">{sub}</text>
            <path d={`M${cx} 54 C ${cx} 76, ${X} 72, ${X} 93`} className="ab-svg-line flow" markerEnd="url(#ab-fa)" />
          </g>
        );
      })}
      {/* main spine edges */}
      {down(148, 176)}{down(228, 256)}{down(308, 324)}{down(420, 460)}{down(512, 540)}{down(592, 620)}{down(672, 688)}{down(784, 824)}{down(876, 904)}
      {label(X, 162, fmtN(n("documents"), "documents"))}
      {label(X, 316, fmtN(n("events"), "events"))}
      {label(X, 440, f ? `yes · ${n("gated")!.toLocaleString()}` : "yes", true)}
      {label(X, 804, f ? `yes · ${n("passed")!.toLocaleString()}` : "yes", true)}
      {/* "no" branches */}
      {diamonds.map((d, i) => {
        const side = at[i === 0 ? "s1" : "s2"], b = box(side);
        const no = f ? (i === 0 ? f.events - f.gated : f.gated - f.passed) : null;
        return (
          <g key={d.id}>
            <path d={`M${X + DW / 2} ${d.cy} H${b.x - 3}`} className="ab-svg-line flow" markerEnd="url(#ab-fa)" />
            {label((X + DW / 2 + b.x) / 2, d.cy - 16, no === null ? "no" : `no · ${no.toLocaleString()}`)}
          </g>
        );
      })}
      {/* diamonds */}
      {diamonds.map((d) => (
        <g key={d.id} className="t-amber">
          <path d={`M${X} ${d.cy - DH / 2} L${X + DW / 2} ${d.cy} L${X} ${d.cy + DH / 2} L${X - DW / 2} ${d.cy} Z`} className="ab-fl-diamond" />
          <text x={X} y={d.cy - 3} textAnchor="middle" className="ab-svg-t sm">{d.t}</text>
          <text x={X} y={d.cy + 14} textAnchor="middle" className="ab-svg-t sm">{d.t2}</text>
        </g>
      ))}
      {/* nodes */}
      {nodes.map((d) => {
        const b = box(d);
        return (
          <g key={d.id} className={d.tone}>
            <rect x={b.x} y={d.y} width={b.w} height={H} rx={d.side ? 8 : 14} className={`ab-svg-stage ${d.side ? "ab-fl-side" : ""}`} />
            <text x={d.x ?? X} y={d.y + 22} textAnchor="middle" className="ab-svg-t">{d.t}</text>
            <text x={d.x ?? X} y={d.y + 40} textAnchor="middle" className="ab-svg-s">{d.s}</text>
          </g>
        );
      })}
      {/* outputs fan out */}
      {outs.map(([t, cx]) => (
        <g key={t}>
          <path d={`M${X} 956 C ${X} 976, ${cx} 970, ${cx} 990`} className="ab-svg-line flow" markerEnd="url(#ab-fa)" />
          <rect x={cx - 85} y={993} width={170} height={36} rx={18} className="ab-svg-out" />
          <text x={cx} y={1016} textAnchor="middle" className="ab-svg-t sm">{t}</text>
        </g>
      ))}
      {/* learning loop: labels feed back into links and scoring (dashed, like a Mermaid feedback edge) */}
      <path d={`M615 1011 H735 V566 H${X + width(at.n5.t, at.n5.s) / 2 + 3}`} className="ab-svg-line dashed ab-fl-back" markerEnd="url(#ab-fa)" />
      <path d={`M735 646 H${X + width(at.n6.t, at.n6.s) / 2 + 3}`} className="ab-svg-line dashed ab-fl-back" markerEnd="url(#ab-fa)" />
      <g className="ab-fl-label back"><rect x={650} y={880} width={104} height={44} rx={10} /><text x={702} y={898} textAnchor="middle">the club changes</text><text x={702} y={914} textAnchor="middle">links, bars</text></g>
    </svg>
  );
}

/** The research pipeline, top to bottom, with live counts and the two places where events stop. */
type VRow =
  | { kind: "stage"; n: number; tone: string; icon: Ico; title: string; detail: string; makes: string; count?: [number, string] }
  | { kind: "gate"; title: string; detail: string; no: string; count?: [number, string] };
function VerticalPipeline({ f }: { f: Funnel | null }) {
  const rows: VRow[] = [
    { kind: "stage", n: 1, tone: "t-blue", icon: "rss", title: "Collect & store", detail: "Every source every 30 to 120 minutes. Publisher, publish time and first-seen time are kept.", makes: "document", count: f ? [f.documents, "articles and filings"] : undefined },
    { kind: "stage", n: 2, tone: "t-blue", icon: "search", title: "Recognise names", detail: "Companies, central banks, commodities and countries, by their aliases; ambiguous tickers need context.", makes: "mention" },
    { kind: "stage", n: 3, tone: "t-green", icon: "cluster", title: "Group into events", detail: "Copies of one wire report collapse into one; similar headlines about the same development join.", makes: "event", count: f ? [f.events, "events"] : undefined },
    { kind: "gate", title: "Relevance gate", detail: "Does it reach a holding through the links, or touch a macro theme we follow?", no: "kept for the record, not analysed", count: f ? [f.gated, "reach the portfolio"] : undefined },
    { kind: "stage", n: 4, tone: "t-green", icon: "check", title: "Check evidence", detail: "Headlines and AI-proposed quotes become claims only if the words are really in the text; agreeing claims become facts with a status.", makes: "claim → fact" },
    { kind: "stage", n: 5, tone: "t-amber", icon: "link", title: "Link to holdings", detail: "Paths up to three steps from the event to each holding, with a strength and a direction.", makes: "implication" },
    { kind: "stage", n: 6, tone: "t-amber", icon: "gauge", title: "Score", detail: "Eight dimensions, weighted; minimum bars on relevance, materiality and evidence.", makes: "score" },
    { kind: "gate", title: "The bar", detail: "Minimum bars met and a score of at least 0.55?", no: "kept and visible on its event page, not briefed", count: f ? [f.passed, "pass"] : undefined },
    { kind: "stage", n: 7, tone: "t-violet", icon: "list", title: "Build the briefing", detail: "Sections, related events folded together, the AI write-up checked against the facts, the portfolio note and performance.", makes: "briefing", count: f ? [f.selected, "in the briefing"] : undefined },
    { kind: "stage", n: 8, tone: "t-violet", icon: "pen", title: "Review & send", detail: "A person labels, approves and sends; or full auto sends at 07:30 Milan.", makes: "email · channel post · labels" },
  ];
  const top = f ? Math.log10(f.documents + 1) : 1;
  const share = (v: number) => Math.max(4, (Math.log10(v + 1) / top) * 100);
  return (
    <div className="ab-vp">
      <div className="ab-vp-sources">{SOURCES.map(([ic, name, sub]) => <span key={name} className="ab-vp-src"><I n={ic} /><b>{name}</b><span>{sub}</span></span>)}</div>
      <div className="ab-vp-spine">
        {rows.map((r, i) => r.kind === "stage" ? (
          <div key={i} className={`ab-vp-row ${r.tone}`}>
            <span className="ab-vp-node">{r.n}</span>
            <div className="ab-vp-card">
              <div className="ab-vp-head"><span className="ab-badge"><I n={r.icon} /></span><b>{r.title}</b><span className="ab-vp-makes">→ {r.makes}</span></div>
              <span className="ab-vp-detail">{r.detail}</span>
            </div>
            {r.count ? <div className="ab-vp-count"><b>{r.count[0].toLocaleString()}</b><span>{r.count[1]}</span><span className="ab-vp-bar"><i style={{ width: `${share(r.count[0])}%` }} /></span></div> : <div className="ab-vp-count empty" />}
          </div>
        ) : (
          <div key={i} className="ab-vp-row gate">
            <span className="ab-vp-diamond" />
            <div className="ab-vp-gate">
              <b>{r.title}</b><span>{r.detail}</span>
              <span className="ab-vp-no"><em>no →</em> {r.no}{f && r.count ? ` (${(r.title === "Relevance gate" ? f.events - f.gated : f.gated - f.passed).toLocaleString()})` : ""}</span>
            </div>
            {r.count ? <div className="ab-vp-count gatec"><b>{r.count[0].toLocaleString()}</b><span>{r.count[1]}</span><span className="ab-vp-bar"><i style={{ width: `${share(r.count[0])}%` }} /></span></div> : <div className="ab-vp-count empty" />}
          </div>
        ))}
      </div>
      <div className="ab-vp-out">{["Email to the club", "Channel post", "Labels → Quality page"].map((t) => <span key={t}>{t}</span>)}</div>
      {f && <p className="small muted" style={{ margin: "10px 0 0" }}>Live counts from the latest briefing, {f.title}. Count bars use a log scale. About 1 in {Math.max(1, Math.round(f.documents / Math.max(1, f.selected)))} things read reaches the email.</p>}
    </div>
  );
}

/** The evidence chain as five small visual cards. */
function EvidenceVisual() {
  return (
    <div className="ab-ev">
      <div className="ab-ev-card t-blue">
        <span className="ab-ev-step">1 · Document</span>
        <div className="ab-doc">
          <div className="ab-doc-src"><span className="ab-pub">N</span>news site · 08:12</div>
          <b>TSMC’s October sales jump on AI chip demand</b>
          <p><span className="ab-line" /><span className="ab-line short" /><mark>October revenue rose 59.7% from a year earlier</mark>, the company said, <span className="ab-line" /></p>
        </div>
      </div>
      <Arrow />
      <div className="ab-ev-card t-teal">
        <span className="ab-ev-step">2 · Claim</span>
        <div className="ab-quote">“October revenue rose 59.7% from a year earlier”</div>
        <div className="ab-check ok">✓ found word for word in the stored text</div>
        <div className="ab-check bad">✗ a quote the AI invents is rejected</div>
      </div>
      <Arrow />
      <div className="ab-ev-card t-green">
        <span className="ab-ev-step">3 · Fact</span>
        <div className="ab-pubs"><span>R</span><span>B</span><span>N</span><span>+1</span></div>
        <span className="badge info dot">Well-sourced</span>
        <span className="small muted">4 independent publishers agree. Copies of one wire report count once.</span>
      </div>
      <Arrow />
      <div className="ab-ev-card t-amber">
        <span className="ab-ev-step">4 · Interpretation</span>
        <span className="ab-why">Why it may matter</span>
        <span className="small">Stronger AI demand supports TSMC’s revenue; the effect on Samsung is unclear.</span>
        <span className="ab-cite">cites fact 1 · no new numbers allowed</span>
      </div>
      <Arrow />
      <div className="ab-ev-card t-violet">
        <span className="ab-ev-step">5 · Implication</span>
        <div className="ab-impl"><span className="ab-impl-node">TSMC</span><span className="badge ok">+</span></div>
        <span className="small muted">directly about a holding, so relevance is high</span>
      </div>
    </div>
  );
}

/** Vietnam Airlines and its real links; the oil path glows. */


/** A real event's score, built from weighted dimensions (event 3493, Mon 30 Nov). */

/** The learning loop as a cycle. */
function LoopCircle() {
  const R = 118, cx = 180, cy = 160;
  const nodes: [string, string, string, number][] = [["Label", "every event", "t-blue", -90], ["Measure", "Quality page", "t-green", 0], ["Change one thing", "link, source, bar", "t-amber", 90], ["Compare", "next week or a replay", "t-violet", 180]];
  const pt = (deg: number, r = R) => [cx + r * Math.cos((deg * Math.PI) / 180), cy + r * Math.sin((deg * Math.PI) / 180)];
  return (
    <svg className="ab-svg ab-loopsvg" viewBox="0 0 360 320" role="img" aria-label="Learning loop: label, measure, change one thing, compare">
      <defs><marker id="ab-arr3" viewBox="0 0 10 10" refX="8" refY="5" markerWidth="7" markerHeight="7" orient="auto"><path d="M0 0 10 5 0 10z" className="ab-svg-head" /></marker></defs>
      <circle cx={cx} cy={cy} r={R} className="ab-loop-ring" />
      {nodes.map(([, , , deg]) => {
        const [x1, y1] = pt(deg + 24), [x2, y2] = pt(deg + 66);
        return <path key={deg} d={`M${x1} ${y1} A ${R} ${R} 0 0 1 ${x2} ${y2}`} className="ab-svg-line flow" markerEnd="url(#ab-arr3)" />;
      })}
      <text x={cx} y={cy - 6} textAnchor="middle" className="ab-svg-t">one change</text>
      <text x={cx} y={cy + 12} textAnchor="middle" className="ab-svg-t">at a time</text>
      {nodes.map(([t, d, tone, deg]) => {
        const [x, y] = pt(deg);
        return (
          <g key={t} className={tone}>
            <rect x={x - 66} y={y - 24} width={132} height={48} rx={14} className="ab-svg-stage" />
            <text x={x} y={y - 3} textAnchor="middle" className="ab-svg-t sm">{t}</text>
            <text x={x} y={y + 13} textAnchor="middle" className="ab-svg-s">{d}</text>
          </g>
        );
      })}
    </svg>
  );
}

/** A real event card with numbered callouts (from briefing #21). */
const LABELS: { k: string; cls: string; means: string; pick: string }[] = [
  { k: "useful", cls: "on-useful", means: "Worth a club member's morning.", pick: "You learned something about a holding or the market you would not want to miss." },
  { k: "irrelevant", cls: "on-irrelevant", means: "True, but it does not matter for our holdings.", pick: "The link to the holding is a stretch, or the news is too small to move anything." },
  { k: "duplicate", cls: "on-duplicate", means: "Already covered.", pick: "Another event in this briefing says the same thing, or it is old news coming back." },
  { k: "misinterpreted", cls: "on-misinterpreted", means: "The facts are right, the reading is wrong.", pick: "\"Why it may matter\" overreaches, or the effect on the holding points the wrong way." },
];
function LabelEvent() {
  const [on, setOn] = useState(0);
  const l = LABELS[on];
  return (
    <div className="ab-label">
      <div className="ab-anno-card">
        <div className="ab-anno-top"><span className="rank" title="Rank in the briefing">1</span><span className="ab-anno-score" title="Score from 0 to 1: 0.55 to get in, 0.70 for a headline"><span className="sb"><i style={{ width: "74%" }} /></span>0.74</span></div>
        <div className="ab-anno-title" title="What happened, in one plain sentence from the verified facts">Exxaro forecasts an 11% jump in 2026 coal exports.</div>
        <div className="ab-anno-why" title="The link to the holdings, written only from the facts"><b>Why it may matter · </b>The increase in coal exports could positively impact Exxaro’s revenue and profitability.</div>
        <div className="ab-anno-meta">
          <span className="badge holdings" title="Section: holdings, macro, opportunities or watching">holdings</span>
          <span className="badge info dot" title="Evidence: Confirmed, Well-sourced, Unverified or Disputed">Well-sourced</span>
          <span className="faint" title="Independent publishers, with copies counted once">commodity · 7 independent sources · Exxaro</span>
        </div>
        <div className="ab-anno-labels" role="radiogroup" aria-label="Try a label">
          {LABELS.map((x, i) => <button key={x.k} role="radio" aria-checked={on === i} className={`label-chip ${on === i ? x.cls : ""}`} onClick={() => setOn(i)}>{x.k}</button>)}
        </div>
      </div>
      <div className="ab-label-side">
        <p className="ab-label-q">Ask of every event: <b>would a club member want this in their morning email?</b></p>
        <div className="ab-label-pick" aria-live="polite">
          <span className={`label-chip ${l.cls}`}>{l.k}</span>
          <b>{l.means}</b>
          <span>Pick it when: {l.pick}</span>
        </div>
        <p className="small muted">Try each label on the card. An important story that is not there? Paste its link in the box under the list.</p>
      </div>
    </div>
  );
}

type Mode = "research" | "admin" | "tech";
type View = Mode | "home";
const MODES: Mode[] = ["admin", "research", "tech"];
const CARDS: Record<Mode, { title: string; short: string; icon: Ico; who: string; blurb: string }> = {
  admin: { title: "How to use", short: "How to use", icon: "list", who: "For every member", blurb: "Your first visit, the five-minute morning routine, and how to label an event." },
  research: { title: "How we carry out the research", short: "Research", icon: "search", who: "For analysts", blurb: "How a day of free news becomes a short, checked morning briefing." },
  tech: { title: "Tech work", short: "Tech work", icon: "gauge", who: "For builders and reviewers", blurb: "What runs where, how the AI is kept honest, and what happens when things fail." },
};

// ---- Tech work: code excerpts, a spec table, live numbers
function Code({ file, note, code }: { file: string; note?: string; code: string }) {
  return (
    <figure className="ab-code">
      <figcaption><span>{file}</span>{note && <em>{note}</em>}</figcaption>
      <pre>{code.split("\n").map((ln, i) => {
        const h = ln.indexOf("#");
        const cmt = h >= 0 && !/["'][^"']*#/.test(ln.slice(0, h + 1)) ? h : -1;
        return <span key={i} className="ln">{cmt >= 0 ? <>{ln.slice(0, cmt)}<i>{ln.slice(cmt)}</i></> : ln}{"\n"}</span>;
      })}</pre>
    </figure>
  );
}
type Ov = { documents_24h: number; events_open: number; llm_calls_24h: number; llm_cost_usd_24h: number; active_profile: number | null };
function LiveStrip() {
  const [o, setO] = useState<Ov | null>(null);
  useEffect(() => { fetch("/api/overview", { credentials: "same-origin" }).then((r) => (r.ok ? r.json() : null)).then(setO).catch(() => {}); }, []);
  const n = (v: number | undefined) => (v === undefined ? "…" : v.toLocaleString("en-GB"));
  const cells: [string, string][] = [
    [n(o?.documents_24h), "documents, 24h"], [n(o?.events_open), "open events"], [n(o?.llm_calls_24h), "model calls, 24h"],
    [o ? `$${o.llm_cost_usd_24h.toFixed(2)}` : "…", "AI cost, 24h"], [o?.active_profile ? `v${o.active_profile}` : "…", "scoring profile"],
  ];
  return <div className="ab-live">{cells.map(([v, k]) => <div key={k}><b>{v}</b><span>{k}</span></div>)}<em>live</em></div>;
}
const CODE_ANCHOR = `class LLMClaim(BaseModel):
    predicate: str = Field(max_length=60)
    value: float | None = None
    unit: str | None = Field(default=None, max_length=30)
    quote: str = Field(description="one sentence copied character for character from the document")

def anchor(quote: str, text: str) -> tuple[int, int] | None:
    """Find \`quote\` in \`text\` ignoring case, spacing, dots and quote styles."""
    fq, _ = fold(quote, lower=True)
    ft, idx = fold(text, lower=True)
    fq = fq.strip()
    if len(fq) < 12:
        return None
    i = ft.find(fq)
    if i < 0:
        return None
    return idx[i], idx[i + len(fq) - 1] + 1`;
const CODE_PATHS = `for hop in range(1, MAX_HOPS + 1):
    nxt: list[Path] = []
    for p in frontier:
        for e in self.into.get(p.holder, []):
            if any(x.holder == e.holder for x in p.edges) or e.holder == p.seed:
                continue  # no cycles
            w = p.weight * e.weight * (HOP_DECAY if hop > 1 else 1.0)
            np = Path(holder=e.holder, seed=p.seed, edges=[*p.edges, e], weight=w)
            nxt.append(np)
            if e.holder in holders and (e.holder not in best or w > best[e.holder].weight):
                best[e.holder] = np
    frontier = sorted(nxt, key=lambda x: -x.weight)[:500]`;
const CODE_PROFILE = `{
  "version": 3, "status": "active",
  "weights":    { "materiality": 0.35, "relevance": 0.25, "evidence_quality": 0.10, "novelty": 0.08,
                  "source_credibility": 0.07, "urgency": 0.07, "confirmation": 0.05, "momentum": 0.03 },
  "gates":      { "relevance": 0.15, "materiality": 0.20, "evidence_quality": 0.01 },
  "thresholds": { "include": 0.55, "headline": 0.70, "watching_materiality": 0.70, "watching_evidence": 0.50 }
}`;
const CODE_CLAIM = `stmt = insert(JobRun).values(task=task, idempotency_key=key, status=RUNNING, ...)
    .on_conflict_do_update(
        index_elements=[t.idempotency_key],
        set_={"status": RUNNING, "attempts": t.attempts + 1, "lease_expires_at": lease, ...},
        where=(t.status == FAILED) | ((t.status == RUNNING) & (t.lease_expires_at < now)),
    ).returning(t.id, t.attempts)
row = session.execute(stmt).first()
return Claim(job_id=row.id, attempt=row.attempts) if row else None`;
const STACK: [string, string, string][] = [
  ["Runtime", "Python 3.13 · FastAPI · SQLAlchemy 2 (sync) · Alembic", "a modular monolith; import-linter enforces the module layers"],
  ["Store", "Postgres 17 + pgvector", "one system of record; links carry valid and recorded time; no graph database"],
  ["Work", "Celery + Redis, one beat scheduler", "at-least-once delivery, made safe by idempotency keys"],
  ["Models", "Ollama · qwen3 8B (temperature 0, 8K context) · bge-m3", "local; typed JSON output with one repair retry; cached by input hash"],
  ["Sources", "Google News RSS · SEC EDGAR · central bank sites · SearXNG", "free, no API keys; one request per host at a time; page fetches obey robots.txt"],
  ["Admin", "Next.js 15 · React 19", "/api proxied so the signed HttpOnly session cookie stays first-party"],
  ["Checks", "pytest on real Postgres (testcontainers) · mypy --strict · ruff", "59 tests; a test fails if a model drifts from its migration"],
];
const FAILS: [string, string, string][] = [
  ["A task runs twice, or on two workers", "Claimed once per natural key in one INSERT … ON CONFLICT … WHERE; leases let a dead worker's job be taken over", "core/jobs.py"],
  ["Two scheduler ticks pick the same source", "SELECT … FOR UPDATE SKIP LOCKED", "worker.py"],
  ["One document fails mid-batch", "Each item in its own savepoint; the rest commits", "documents/service.py"],
  ["The model invents a quote", "anchor() cannot find it in the stored text, so the claim is dropped", "evidence/service.py"],
  ["The model invents a cause or gives advice", "Regex checks for causal phrases and buy/sell words; falls back to a template note", "analysis/portfolio_note.py"],
  ["The engine was off for the window", "No collection, no briefing: the day shows as missed. Coverage under 50% is flagged", "pipeline.py"],
  ["An email send is retried", "Resend Idempotency-Key, or a fixed outbox file name", "delivery/send.py"],
];

// ---- Tech work: how news finds a holding, and how an event is scored (plain worked examples)
const VNA_LINKS: [string, string, number, string][] = [
  ["Vietnam", "where it operates", 0.9, "depends"],
  ["Airlines", "its industry", 0.8, "depends"],
  ["Jet fuel", "its biggest cost", 0.6, "hurts"],
  ["Vietnamese dong", "its currency", 0.4, "depends"],
  ["Vietjet", "its competitor", 0.3, "depends"],
];
function ReachExample() {
  const steps: [string, string, string][] = [["1.00", "start", "the news itself"], ["0.90", "× 0.9", "oil sets the price of jet fuel"], ["0.54", "× 0.6", "jet fuel is a big cost for the airline"], ["0.32", "× 0.6", "every extra step fades the signal"]];
  return (
    <div className="ab-reach">
      <div className="ab-reach-col">
        <p className="ab-mini-h">1 · We list what moves each holding</p>
        <div className="ab-links">
          <div className="head"><span>Vietnam Airlines is moved by</span><span>strength</span><span>if it rises</span></div>
          {VNA_LINKS.map(([t, why, w, dir]) => (
            <div key={t} className={t === "Jet fuel" ? "hot" : ""}>
              <span><b>{t}</b> <em>{why}</em></span>
              <span className="ab-wbar"><i style={{ width: `${w * 100}%` }} /><small>{w.toFixed(1)}</small></span>
              <span className={dir === "hurts" ? "neg" : "muted"}>{dir === "hurts" ? "hurts (−)" : "depends"}</span>
            </div>
          ))}
        </div>
        <p className="small muted">Strength is 0 to 1: how much of the company the thing touches. Each link is checked against annual reports.</p>
      </div>
      <div className="ab-reach-col">
        <p className="ab-mini-h">2 · News travels along those links</p>
        <div className="ab-chain2">
          <span className="n t-blue">Oil jumps 8%</span><i>→</i><span className="n t-amber">Jet fuel</span><i>→</i><span className="n t-green">Vietnam Airlines</span>
        </div>
        <ol className="ab-calc">
          {steps.map(([v, op, why]) => <li key={why}><b>{v}</b><span className="op">{op}</span><span>{why}</span></li>)}
        </ol>
        <div className="ab-verdict"><b>Relevance 0.32</b> is above the 0.15 floor, so the oil story reaches Vietnam Airlines, marked <span className="badge bad">−</span> because dearer fuel hurts it. The article never named the airline.</div>
      </div>
    </div>
  );
}

const SCORE_ROWS: [string, string, string, number, number][] = [
  ["Does it touch our holdings?", "Relevance", "the path strength from the step above", 0.97, 0.25],
  ["Is it big?", "Materiality", "the kind of event, raised for a large % move", 0.6, 0.35],
  ["Is it new?", "Novelty", "unlike the last 30 days of news on the company", 0.45, 0.08],
  ["Are the facts checked?", "Evidence", "Confirmed 1.0, Well-sourced 0.75, Unverified 0.2 to 0.4", 0.75, 0.1],
  ["Who reported it?", "Credibility", "the best source: company or regulator 1.0, major press 0.8", 0.8, 0.07],
  ["Is it time-sensitive?", "Urgency", "fades as the news gets older", 0.17, 0.07],
  ["Is the theme heating up?", "Momentum", "topic growth; not built yet, so always 0", 0, 0.03],
  ["How many outlets have it?", "Confirmation", "independent publishers, copies counted once", 1, 0.05],
];
function ScoreExample() {
  const total = SCORE_ROWS.reduce((a, r) => a + r[3] * r[4], 0);
  return (
    <div className="ab-scoreex">
      <div className="ab-scoreex-head"><span className="ab-eg">a real event</span><b>“Samsung joins Tesla, China’s Unitree in humanoid robot race”</b></div>
      <div className="ab-stable" role="table">
        <div className="head" role="row"><span>The question</span><span>Answer, 0 to 1</span><span>Weight</span><span>Points</span></div>
        {SCORE_ROWS.map(([q, name, how, v, w]) => (
          <div key={name} role="row">
            <span><b>{q}</b><em>{name}: {how}</em></span>
            <span className="ab-wbar"><i style={{ width: `${v * 100}%` }} /><small>{v.toFixed(2)}</small></span>
            <span className="w">× {Math.round(w * 100)}%</span>
            <span className="pts">{(v * w).toFixed(2)}</span>
          </div>
        ))}
        <div className="total" role="row"><span>Score: the points added up</span><span /><span /><span className="pts">{total.toFixed(2)}</span></div>
      </div>
      <p className="ab-mini-h" style={{ marginTop: 18 }}>Then three rules decide what happens to it</p>
      <ol className="ab-ladder">
        <li className="pass"><b>Minimum bars</b><span>Relevance at least 0.15, materiality at least 0.20, and some evidence. Fail one and the event is out, however high the score.</span><em>passes</em></li>
        <li className="pass"><b>Score 0.55 or more</b><span>It goes in the briefing.</span><em>0.68</em></li>
        <li className="miss"><b>Score 0.70 or more</b><span>It becomes a headline and is never trimmed on a busy day.</span><em>just under</em></li>
      </ol>
      <div className="ab-verdict">So this event is <b>in the briefing, in the holdings section</b>, but not a headline. A briefing holds up to 15 events; only on a busy day are the weakest trimmed, toward 70% holdings, 20% macro, 10% opportunities.</div>
    </div>
  );
}

function CardStage({ k, f }: { k: Mode; f: Funnel | null }) {
  if (k === "admin") return (
    <div className="ab-stage-use" aria-hidden>
      <div className="mini-card back" />
      <div className="mini-card">
        <div className="mini-top"><i className="r" /><i className="s" /></div>
        <i className="l1" /><i className="l2" />
        <div className="mini-chips"><span className="on">✓ useful</span><span>irrelevant</span><span>duplicate</span></div>
      </div>
      <span className="mini-clock"><I n="clock" />5 min</span>
    </div>
  );
  if (k === "research") {
    const rows: [string, number | undefined, string][] = [["read", f?.documents, "t-blue"], ["events", f?.events, "t-teal"], ["in the email", f?.selected, "t-green"]];
    const max = Math.max(1, f?.documents ?? 1);
    return (
      <div className="ab-stage-funnel" aria-label={f ? `Latest briefing: ${f.documents} read, ${f.events} events, ${f.selected} in the email` : "Latest briefing"}>
        {rows.map(([t, v, tone], i) => (
          <div key={t} className={`fun-row ${tone}`}>
            <span className="fun-bar"><i style={{ width: `${v === undefined ? [100, 55, 12][i] : Math.max(6, Math.sqrt(v / max) * 100)}%` }} /></span>
            <span className="fun-v">{v === undefined ? "…" : v.toLocaleString("en-GB")}</span><span className="fun-t">{t}</span>
          </div>
        ))}
        <span className="fun-cap">{f ? `latest briefing · ${f.title}` : "latest briefing"}</span>
      </div>
    );
  }
  return (
    <div className="ab-stage-term" aria-hidden>
      <div className="term-bar"><i /><i /><i /></div>
      <div className="term-body">
        <span><b>$</b> make up</span>
        <span className="ok">✓ postgres ✓ redis ✓ worker ✓ api</span>
        <span className="dim">local AI · $0 a month</span>
      </div>
    </div>
  );
}

function InfoHome({ onMode }: { onMode: (m: Mode) => void }) {
  const f = useFunnel();
  return (
    <div className="info-content">
      <section>
        <p className="info-lead">{HOME_LEAD}</p>
      </section>
      <section className="ab-home">
        {MODES.map((k, i) => (
          <button key={k} className={`ab-home-card c-${k}`} onClick={() => onMode(k)}>
            <span className="ab-stage"><CardStage k={k} f={f} /></span>
            <span className="ab-home-top"><span>0{i + 1}</span><span>{CARDS[k].who}</span></span>
            <b>{CARDS[k].title}</b>
            <span className="ab-home-blurb">{CARDS[k].blurb}</span>
            <span className="ab-home-meta"><I n={CARDS[k].icon} />{TOC[k].length} sections<span className="arrow" aria-hidden>→</span></span>
          </button>
        ))}
      </section>
      <ClubFooter />
    </div>
  );
}

function ClubFooter() {
  return (
    <footer className="info-foot">
      <img src="/bsemc-logo.png" alt="BSEMC" width={64} height={64} />
      <div>
        <b>Bocconi Students Emerging Markets Club</b>
        <span>Flagship ONE · research engine · Milano</span>
      </div>
      <p>A learning club&apos;s research tool, not investment advice.</p>
    </footer>
  );
}
const TOC: Record<Mode, [string, string][]> = {
  admin: [["first", "First visit"], ["routine", "Daily five minutes"], ["reading", "Labelling an event"], ["weekly", "Weekly check"], ["life", "A briefing's life"], ["when", "Schedule"], ["pages", "Pages"]],
  research: [["pipeline", "Pipeline"], ["honest", "Honest by design"], ["loop", "Learning loop"], ["email", "Sample email"]],
  tech: [["system", "What runs where"], ["under", "The stack"], ["evidence", "Keeping the AI honest"], ["exposure", "Finding holdings"], ["scoring", "Scoring"], ["safe", "Failing safely"], ["run", "Run it"]],
};
const HOME_LEAD = <>A research assistant for the club&apos;s emerging-markets portfolio. It reads free sources all day, groups what it reads into <b>events</b>, keeps only what is <b>verified</b> and <b>relevant to our holdings</b>, and writes one short briefing each morning in which every line can be traced back to its source. Your labels then teach the club what to fix.</>;
const LEAD: Record<Mode, JSX.Element> = {
  admin: <>Everything a club member needs: what to do on your first visit, the <b>five minutes</b> each morning, how to <b>label</b> an event, and where things live in the admin.</>,
  research: <>We treat the <b>event</b>, not the article, as the unit of research. Hundreds of free articles a day are grouped into events, <b>checked against their sources</b>, linked to our holdings, scored, and only the few that matter reach the morning email.</>,
  tech: <>How it is built and why. One Python engine and one database on one computer, a <b>local AI model</b> that is never trusted with a fact, and <b>no running cost</b>: free sources, no paid APIs.</>,
};

function InfoContent({ mode, onMode }: { mode: Mode; onMode: (m: Mode) => void }) {
  const f = useFunnel();
  const jump = (id: string) => document.getElementById(`ab-${id}`)?.scrollIntoView({ behavior: "smooth", block: "start" });
  return (
    <div className="info-content">
      <section>
        <p className="info-lead">{LEAD[mode]}</p>
        <nav className="ab-contents" aria-label="On this page">{TOC[mode].map(([id, t], i) => (
          <button key={id} onClick={() => jump(id)}><span>{String(i + 1).padStart(2, "0")}</span>{t}</button>
        ))}</nav>
      </section>

      {mode === "research" && <>
      <section id="ab-pipeline">
        <h3>The research pipeline</h3>
        <p className="info-note">Four kinds of free source flow down through eight stages and two checkpoints. Each stage keeps what it makes, so every line in a briefing can be traced back.</p>
        <div className="ab-desktop"><FlowPipeline f={f} /></div>
        <div className="ab-mobile"><VerticalPipeline f={f} /></div>
        {f && <p className="small muted ab-desktop" style={{ marginTop: 6 }}>Live counts on the arrows from the latest briefing, {f.title}: about 1 in {Math.max(1, Math.round(f.documents / Math.max(1, f.selected)))} things read reaches the email.</p>}
      </section>







      <section id="ab-honest">
        <h3>Honest by design</h3>
        <p className="info-note">Every fact in a briefing carries one of four labels, decided by code from who reported it, never by the AI.</p>
        <div className="ab-badges">{BADGES.map(([tone, t, d]) => (
          <div key={t}><span className={`badge ${tone} dot`}>{t}</span><span>{d}</span></div>
        ))}</div>
        <div className="ab-rules" style={{ marginTop: 14 }}>
          <div><I n="check" /><span>Each fact rests on a quote that code finds word for word in a stored article. The AI never supplies a link, a date or a number.</span></div>
          <div><I n="rss" /><span>Free sources only. Paywalled sources help us find a story but are never linked.</span></div>
          <div><I n="pen" /><span>A person signs off every briefing before it goes out under BSEMC&apos;s name, unless full auto is switched on.</span></div>
          <div><I n="star" /><span>&quot;Why it may matter&quot; is analysis, marked as such, and never investment advice.</span></div>
        </div>
      </section>

      <section id="ab-loop">
        <h3>The learning loop</h3>
        <div className="ab-loopwrap">
          <LoopCircle />
          <div className="ab-loopside">
            <p className="info-note" style={{ marginTop: 0 }}>Labels never change the scoring by themselves. A person reads the pattern and makes <b>one</b> deliberate change, then checks the next week (or a replay of past days) before trusting it.</p>
            <div className="ab-example"><b>Example.</b> Over a week, 6 of 9 copper-related events on BHP are labelled irrelevant. The club lowers the copper link for BHP from 0.5 to 0.2, replays last week to check nothing useful disappears, and watches the useful share. <span className="ab-eg">illustrative</span></div>
          </div>
        </div>
        <div className="ab-diag">
          <div className="ab-diag-row head"><span>If many events are labelled…</span><span>it usually means</span><span>so the club changes</span></div>
          <div className="ab-diag-row"><span><span className="label-chip on-irrelevant">irrelevant</span></span><span>a link that is too broad, or a bar that is too low</span><span>weaken or remove the link, or raise the 0.55 bar</span></div>
          <div className="ab-diag-row"><span><span className="label-chip on-duplicate">duplicate</span></span><span>one development was not grouped, or old news came back</span><span>the grouping and repeat thresholds</span></div>
          <div className="ab-diag-row"><span><span className="label-chip on-misinterpreted">misinterpreted</span></span><span>a link points the wrong way, or the write-up overreaches</span><span>the link&apos;s direction, or the write-up instructions</span></div>
          <div className="ab-diag-row"><span><span className="label-chip">missed</span></span><span>a source, search term or company name is missing</span><span>add the search term, alias or source</span></div>
          <div className="ab-diag-row"><span><span className="label-chip on-useful">useful</span></span><span>working as intended</span><span>nothing: protect it when changing other things</span></div>
        </div>
      </section>

      <section id="ab-email">
        <h3>What arrives in the inbox</h3>
        <p className="info-note">The latest real briefing, exactly as recipients receive it. Scroll inside the frame.</p>
        {f?.emailId ? (
          <div className="ab-mail">
            <div className="ab-mail-bar"><i /><i /><i /><span>{f.subject ?? "BSEMC briefing"}</span></div>
            <iframe title="Sample briefing email" src={`/api/digests/${f.emailId}/html`} loading="lazy" />
            <a className="ab-mail-open" style={{ width: "100%", maxWidth: "none" }} href={`/digests/${f.emailId}`}>Open this briefing in the admin →</a>
          </div>
        ) : <div className="empty small">No briefing with events yet. One appears here after the first scheduled run.</div>}
      </section>




      </>}

      {mode === "admin" && <>
      <section id="ab-first">
        <h3>Your first visit</h3>
        <div className="ab-rules">
          <div><I n="people" /><span><b>Sign in</b> with the club login. Everyone shares one login.</span></div>
          <div><I n="pen" /><span><b>Give your name</b> when asked. It signs your labels and approvals; change it any time from the name chip in the header.</span></div>
          <div><I n="home" /><span><b>Start on Overview.</b> It shows whether the engine is running, when the next briefing is due, and any missed days.</span></div>
          <div><I n="mail" /><span><b>Open the latest briefing</b> and read its Email tab: that is exactly what the club receives.</span></div>
        </div>
      </section>

      <section id="ab-routine">
        <h3>Your daily five minutes</h3>
        <div className="ab-routine">
          {[["mail", "Open today's briefing", "Briefings, top row. It is built at 07:30 Milan; Overview warns if a day was missed.", "t-blue"],
            ["tag", "Review and label", "Review tab: read each event, mark it useful, irrelevant, duplicate or misinterpreted. Paste any missed event.", "t-green"],
            ["search", "Check the email", "Email tab: exactly what the club receives.", "t-amber"],
            ["pen", "Approve, then send", "Your name signs it. Unsent briefings expire after 36 hours.", "t-violet"],
            ["chat", "Share if useful", "Channel post tab: plain text for the club's channel.", "t-teal"]].map(([ic, t, d, tone], i) => (
            <div key={t} className={`ab-rstep ${tone}`}><span className="ab-num">{i + 1}</span><span className="ab-badge"><I n={ic as Ico} /></span><div><b>{t}</b><span>{d}</span></div></div>
          ))}
        </div>
      </section>

      <section id="ab-reading">
        <h3>Labelling an event</h3>
        <LabelEvent />
      </section>

      <section id="ab-weekly">
        <h3>Once a week: the quality check</h3>
        <p className="info-note">Open <b>Briefings → Quality</b>. Built from everyone&apos;s labels, it shows the <b>useful share</b> (watch the trend, not one day), how many of the <b>top 5</b> were useful, which <b>section or person</b> stands out, and every <b>missed story</b>.</p>
        <button className="ab-next-card" onClick={() => onMode("research")}>
          <span className="ab-badge"><I n="search" /></span>
          <span><b>Spotted a pattern?</b><span>The learning loop shows what it usually means and the one change to make.</span></span>
          <span className="arrow" aria-hidden>→</span>
        </button>
      </section>

<section id="ab-life">
        <h3>A briefing&apos;s life</h3>
        <div className="ab-status">
          {STATUS_FLOW.map((st, i) => (
            <div key={st.k} className="ab-status-step">
              <div className="ab-status-box"><span className={`badge ${st.tone} dot`}>{st.k}</span><span>{st.text}</span></div>
              {i < STATUS_FLOW.length - 1 && <Arrow />}
            </div>
          ))}
        </div>
        <div className="ab-branches">
          <div className="ab-branch t-green"><b>Full auto</b> skips the sign-off: assembled goes straight to sent, logged as approved by &quot;auto&quot;.</div>
          <div className="ab-branch t-amber"><span className="badge dot">expired</span> Left unsent for 36 hours (7 days for a monthly report): its news is too old to send.</div>
          <div className="ab-branch t-violet"><span className="badge violet dot">preview</span> Test runs and replays. Never emailed; hidden behind “Show test runs”.</div>
        </div>
      </section>

<section id="ab-when">
        <h3>When things happen <span className="ab-tz">Milan time</span></h3>
        <div className="ab-timeline">
          <div className="ab-tl"><span className="ab-dot t-blue" /><b>All day</b><span>Each source is collected every 30 to 120 minutes while the computer and Docker are running.</span></div>
          <div className="ab-tl"><span className="ab-dot t-amber" /><b>07:30 daily</b><span>The briefing is built for the last 24 hours, then waits for approval (or sends itself in full auto).</span></div>
          <div className="ab-tl"><span className="ab-dot t-green" /><b>Weekly</b><span>The EM universe is rebuilt from the latest index holdings and prices.</span></div>
          <div className="ab-tl"><span className="ab-dot t-violet" /><b>1st of the month</b><span>The monthly report: the month&apos;s strongest events, at most two per holding, and performance against EEM.</span></div>
          <div className="ab-tl warn"><span className="ab-dot t-red" /><b>If the engine is off</b><span>That day is listed under Missed briefings on Overview. It is not rebuilt later: the news would be stale.</span></div>
        </div>
      </section>

<section id="ab-pages">
        <h3>The pages</h3>
        <div className="ab-pages">{PAGES.map(([ic, t, d]) => (
          <div key={t} className="ab-page"><span className="ab-badge"><I n={ic} /></span><div><b>{t}</b><span>{d}</span></div></div>
        ))}</div>
      </section>

      </>}

      {mode === "tech" && <>
<section id="ab-system">
        <h3>What runs where</h3>
        <div className="ab-desktop"><SystemSvg /></div>
        <ul className="ab-mobile ab-sys">
          <li className="t-blue"><b>Internet</b> free sources only</li>
          <li className="t-green"><b>Worker</b> (Docker) collects, analyses, builds briefings; asks the <b>local AI model</b> (Ollama on the Mac)</li>
          <li className="t-amber"><b>Scheduler + job queue</b> (Docker) start the work every minute</li>
          <li className="t-teal"><b>Database</b> (Postgres) keeps everything, with vectors for similar headlines</li>
          <li className="t-violet"><b>API + admin site</b> this site, at localhost:3000</li>
          <li className="t-amber"><b>Email</b> through Resend, or saved to the outbox folder</li>
        </ul>
        <LiveStrip />
      </section>

      <section id="ab-under">
        <h3>The stack</h3>
        <div className="ab-spec">{STACK.map(([k, v, why]) => <div key={k}><span className="k">{k}</span><b>{v}</b><span>{why}</span></div>)}</div>
      </section>

      <section id="ab-evidence">
        <h3>Keeping the AI honest</h3>
        <p className="info-note">The model only proposes; code decides. It returns typed JSON, each claim carries a quote, and the quote must be found in the stored text or the claim is dropped. <span className="ab-eg">illustrative example</span></p>
        <EvidenceVisual />
        <Code file="evidence/service.py" note="the model's output schema, and the check every quote must pass" code={CODE_ANCHOR} />
      </section>

      <section id="ab-exposure">
        <h3>How news finds our holdings</h3>
        <p className="info-note">Most news that matters to a holding never names it: a story about oil prices says nothing about an airline, yet it changes the airline&apos;s costs. So the engine follows links from the news to our companies. <span className="ab-eg">real links, illustrative news</span></p>
        <ReachExample />
        <Code file="knowledge/graph.py" note="best path to each holding: a bounded, cycle-free walk backwards over the links" code={CODE_PATHS} />
      </section>

      <section id="ab-scoring">
        <h3>How an event is scored</h3>
        <p className="info-note">The score answers one question: <b>how much should a club member care, from 0 to 1?</b> Code answers eight smaller questions, each 0 to 1, multiplies each by how much it counts, and adds them up. Here is a real event, line by line.</p>
        <ScoreExample />
        <Code file="scoring_profile (Postgres)" note="the active profile; weights change only as a new version, never automatically" code={CODE_PROFILE} />
      </section>

<section id="ab-safe">
        <h3>Failing safely</h3>
        <div className="ab-fails">
          <div className="head"><span>Failure</span><span>Guard</span><span>Where</span></div>
          {FAILS.map(([f, g, w]) => <div key={f}><b>{f}</b><span>{g}</span><code>{w}</code></div>)}
        </div>
        <Code file="core/jobs.py" note="the claim: two concurrent claimers cannot both win (condensed)" code={CODE_CLAIM} />
      </section>

      <section id="ab-run">
        <h3>Run it yourself</h3>
        <ol className="ab-run">
          <li><b>Start the engine</b><code>make up</code><span>Postgres, Redis, SearXNG, the API, the worker and the scheduler, all in Docker.</span></li>
          <li><b>Get the local AI model</b><code>make ollama-model</code><span>Qwen3 8B and bge-m3 through Ollama; free, nothing leaves the computer.</span></li>
          <li><b>Set the admin sign-in</b><code>cd backend &amp;&amp; uv run bsemc admin-user</code><span>Asks for a password and writes it, hashed, to the local .env.</span></li>
          <li><b>Open the admin</b><code>cd web &amp;&amp; pnpm dev</code><span>At localhost:3000.</span></li>
          <li><b>Check a change</b><code>make test &amp;&amp; make lint</code><span>Tests on a real Postgres; ruff, mypy --strict and module layers.</span></li>
        </ol>
      </section>


      </>}

      <ClubFooter />
    </div>
  );
}
