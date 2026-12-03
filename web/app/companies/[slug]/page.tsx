"use client";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { use, useEffect, useMemo, useState } from "react";
import { CLUB_TZ, api, fmt } from "@/lib/api";
import { Badge, Loading, PageHead, Stat, Tip, Toast } from "@/lib/ui";

type Ev = {
  id: number; title: string; type: string; first_reported_at: string; sources: number; primary: boolean;
  fact_status: string | null; score: number | null; passed: boolean | null; direct: boolean;
  direction: string | null; path_weight: number | null; briefings: { id: number; title: string; status: string }[];
};
type Company = {
  entity: { slug: string; name: string; legal_name: string; kind: string; country: string | null };
  listing: { mic: string; code: string; currency: string | null } | null;
  prices: { day: string; close: number }[];
  events: Ev[];
  moved_by: { name: string; slug: string; kind: string; channel: string; weight: number; sensitivity: number }[];
};

const RANGES = [30, 90, 180] as const;

export default function CompanyPage({ params }: { params: Promise<{ slug: string }> }) {
  const { slug } = use(params);
  const [days, setDays] = useState<number>(90);
  const [c, setC] = useState<Company | null>(null);
  const [err, setErr] = useState("");
  const [onlyBriefed, setOnlyBriefed] = useState(false);
  useEffect(() => { setC(null); api<Company>(`/api/companies/${slug}?days=${days}`).then(setC).catch((e) => setErr(String(e))); }, [slug, days]);
  const shown = useMemo(() => (c?.events ?? []).filter((e) => !onlyBriefed || e.briefings.length > 0), [c, onlyBriefed]);
  if (!c) return err ? <Toast msg={err} /> : <Loading rows={6} />;
  const briefed = c.events.filter((e) => e.briefings.length > 0).length;
  const confirmed = c.events.filter((e) => e.fact_status === "primary_confirmed" || e.fact_status === "well_sourced").length;
  const first = c.prices[0]?.close, last = c.prices[c.prices.length - 1]?.close;
  const change = first && last ? (last / first - 1) * 100 : null;
  // group by day for the timeline
  const byDay = new Map<string, Ev[]>();
  for (const e of shown) { const k = new Date(e.first_reported_at).toLocaleDateString("en-CA", { timeZone: CLUB_TZ }); byDay.set(k, [...(byDay.get(k) ?? []), e]); }
  return (
    <>
      <PageHead
        back="/watchlists" crumbs={<><Link href="/watchlists">Watchlist</Link> / {c.entity.name}</>}
        title={c.entity.name}
        sub={<span className="row" style={{ gap: 8 }}>
          {c.listing && <span className="mono small">{c.listing.code} · {c.listing.mic}{c.listing.currency ? ` · ${c.listing.currency}` : ""}</span>}
          <span className="small muted">{c.entity.legal_name}</span>
        </span>}
      >
        <div className="seg">{RANGES.map((r) => <button key={r} className={days === r ? "on" : ""} onClick={() => setDays(r)}>{r} days</button>)}</div>
      </PageHead>
      {c.moved_by.length > 0 && (
        <div className="moved-by">
          <Tip text="The exposure links briefings follow to decide whether an event matters for this company. (+) it benefits when the thing rises, (−) it is hurt. Edited in data/registry/knowledge.yaml.">Moved by</Tip>
          {c.moved_by.map((m) => (
            <Tip key={m.slug + m.channel} text={`${m.channel.replace(/_/g, " ")} · strength ${m.weight.toFixed(2)}${m.sensitivity > 0 ? " · benefits when it rises" : m.sensitivity < 0 ? " · hurt when it rises" : ""}`}>
              <span className="chip">{m.name}{m.sensitivity > 0 ? " (+)" : m.sensitivity < 0 ? " (−)" : ""}</span>
            </Tip>
          ))}
        </div>
      )}

      <div className="stats">
        <Stat value={c.events.length} label="Events" hint="Developments that name this company, or reach it through an exposure path of strength 0.15 or more." />
        <Stat value={briefed} label="In briefings" hint="Events that made it into a daily, weekly or monthly briefing. Click to show only those." onOpen={() => setOnlyBriefed(!onlyBriefed)} active={onlyBriefed} />
        <Stat value={confirmed} label="Confirmed or well-sourced" hint="Events whose main fact is confirmed by the primary source or by independent publishers." />
        <Stat value={change === null ? "–" : `${change >= 0 ? "+" : ""}${change.toFixed(1)}%`} label={`Price, ${days} days`} hint="Change in the stored daily close over the range, in the listing's currency. Free data; may lag." />
      </div>

      {c.prices.length > 1 && <PriceChart prices={c.prices} events={c.events} currency={c.listing?.currency ?? null} />}

      <div className="card">
        <div className="card-head">
          <h3>Timeline</h3>
          <label className="check-toggle"><input type="checkbox" checked={onlyBriefed} onChange={() => setOnlyBriefed(!onlyBriefed)} /> Only events in briefings</label>
        </div>
        {shown.length === 0 && <div className="empty">No events in this range.</div>}
        <div className="timeline">
          {[...byDay.entries()].map(([day, evs]) => (
            <div key={day} className="tl-day">
              <div className="tl-date">{new Date(day + "T00:00:00").toLocaleDateString("en-GB", { day: "numeric", month: "short" })}</div>
              <div className="tl-items">{evs.map((e) => (
                <Link key={e.id} href={`/events/${e.id}`} className={`tl-item ${e.briefings.length ? "briefed" : ""}`}>
                  <div className="title">{e.title}</div>
                  <div className="meta">
                    {e.fact_status && <Badge value={e.fact_status} dot />}
                    <span>{e.type}</span>
                    <span>· {e.sources} source{e.sources === 1 ? "" : "s"}</span>
                    {!e.direct && e.path_weight !== null && <Tip text="Not about the company by name: it reaches it through an exposure path of this strength (0 to 1).">· via exposure {e.path_weight.toFixed(2)}</Tip>}
                    {e.direction && e.direction !== "unclear" && <Badge value={e.direction} />}
                    {e.score !== null && <span className="mono">· score {e.score.toFixed(2)}</span>}
                    {e.briefings.map((b) => <span key={b.id} className="kind-tag">{b.title}</span>)}
                  </div>
                </Link>
              ))}</div>
            </div>
          ))}
        </div>
      </div>
      <p className="small faint">Dates are when the event was first reported, in Milan time.</p>
    </>
  );
}

function PriceChart({ prices, events, currency }: { prices: { day: string; close: number }[]; events: Ev[]; currency: string | null }) {
  const router = useRouter();
  const [hover, setHover] = useState<number | null>(null);
  const W = 1000, H = 200, P = 10;
  const closes = prices.map((p) => p.close);
  const lo = Math.min(...closes), hi = Math.max(...closes), span = hi - lo || 1;
  const x = (i: number) => P + (i / (prices.length - 1)) * (W - 2 * P);
  const y = (v: number) => H - P - ((v - lo) / span) * (H - 2 * P);
  const path = prices.map((p, i) => `${i ? "L" : "M"}${x(i).toFixed(1)},${y(p.close).toFixed(1)}`).join(" ");
  // events by trading day: an event reported on a weekend or holiday belongs to the next close
  const byIdx = new Map<number, Ev[]>();
  for (const e of events) {
    const d = new Date(e.first_reported_at).toLocaleDateString("en-CA", { timeZone: CLUB_TZ });
    const i = prices.findIndex((p) => p.day >= d);
    if (i >= 0) byIdx.set(i, [...(byIdx.get(i) ?? []), e]);
  }
  const marks = [...byIdx.entries()].filter(([, evs]) => evs.some((e) => e.briefings.length > 0));
  const pick = (clientX: number, el: Element) => {
    const r = el.getBoundingClientRect();
    const frac = (clientX - r.left) / r.width;
    setHover(Math.max(0, Math.min(prices.length - 1, Math.round(((frac * W - P) / (W - 2 * P)) * (prices.length - 1)))));
  };
  const money = (v: number) => `${v.toLocaleString("en-GB", { maximumFractionDigits: v < 100 ? 2 : 0 })}${currency ? ` ${currency}` : ""}`;
  const pct = (a: number, b: number) => { const v = (a / b - 1) * 100; return `${v >= 0 ? "+" : ""}${v.toFixed(1)}%`; };
  const h = hover !== null ? prices[hover] : null;
  const hEvs = hover !== null ? [...(byIdx.get(hover) ?? [])].sort((a, b) => b.briefings.length - a.briefings.length || (b.score ?? 0) - (a.score ?? 0)) : [];
  const day = (d: string) => new Date(d + "T12:00:00").toLocaleDateString("en-GB", { day: "numeric", month: "short" });
  return (
    <div className="card">
      <div className="card-head">
        <h3>Price and briefed events</h3>
        <span className="small faint">Daily close{currency ? ` in ${currency}` : ""} · <span className="legend-dot" /> an event that made a briefing · hover for details, click a dot to open it</span>
      </div>
      <div className="chart-wrap" onPointerLeave={() => setHover(null)}>
        <div className="chart-y"><span>{money(hi)}</span><span>{money(lo)}</span></div>
        <div className="chart-plot">
          <div className="chart-area">
          <svg
            className="price-chart" viewBox={`0 0 ${W} ${H}`} preserveAspectRatio="none" role="img"
            aria-label={`Daily closing price from ${prices[0].day} to ${prices[prices.length - 1].day}`}
            onPointerMove={(e) => pick(e.clientX, e.currentTarget)}
            onPointerDown={(e) => pick(e.clientX, e.currentTarget)}
            onClick={() => { if (hover !== null) { const b = (byIdx.get(hover) ?? []).find((e) => e.briefings.length); if (b) router.push(`/events/${b.id}`); } }}
            style={{ cursor: hover !== null && byIdx.get(hover)?.some((e) => e.briefings.length) ? "pointer" : "crosshair" }}
          >
            <path d={`${path} L${x(prices.length - 1)},${H} L${x(0)},${H} Z`} className="area" />
            <path d={path} className="line" vectorEffect="non-scaling-stroke" />
            {hover !== null && <line x1={x(hover)} x2={x(hover)} y1={0} y2={H} className="cross" vectorEffect="non-scaling-stroke" />}
          </svg>
          {/* dots as HTML so they stay round on a stretched chart */}
          {marks.map(([i]) => <span key={i} className="chart-mark" style={{ left: `${(x(i) / W) * 100}%`, top: `${(y(prices[i].close) / H) * 100}%` }} />)}
          {h && hover !== null && <span className="chart-hover-dot" style={{ left: `${(x(hover) / W) * 100}%`, top: `${(y(h.close) / H) * 100}%` }} />}
          {h && hover !== null && (
            <div className={`chart-tip ${x(hover) / W > 0.6 ? "left" : ""}`} style={{ left: `${(x(hover) / W) * 100}%` }}>
              <div className="tip-head"><b>{day(h.day)}</b><span>{money(h.close)}</span></div>
              <div className="small muted">{pct(h.close, prices[0].close)} since {day(prices[0].day)}{hover > 0 ? ` · ${pct(h.close, prices[hover - 1].close)} on the day` : ""}</div>
              {hEvs.length > 0 && (
                <ul>{hEvs.slice(0, 3).map((e) => <li key={e.id} className={e.briefings.length ? "briefed" : ""}>{e.briefings.length ? "● " : ""}{e.title}</li>)}
                  {hEvs.length > 3 && <li className="faint">+ {hEvs.length - 3} more that day</li>}</ul>
              )}
            </div>
          )}
          </div>
          <div className="chart-x"><span>{day(prices[0].day)}</span><span>{day(prices[Math.floor(prices.length / 2)].day)}</span><span>{day(prices[prices.length - 1].day)}</span></div>
        </div>
      </div>
    </div>
  );
}
