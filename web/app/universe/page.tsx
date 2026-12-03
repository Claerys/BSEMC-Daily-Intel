"use client";
import Link from "next/link";
import { useEffect, useState } from "react";
import { api, fmt } from "@/lib/api";
import { Badge, Loading, PageHead, Stat, Tip, Toast } from "@/lib/ui";
import { useBoxLink } from "@/lib/nav";

type Row = {
  id: number; name: string; code: string; symbol: string | null; symbol_status: string; country: string | null; currency: string;
  weight: number; source: string; sector: string | null; industry: string | null; metrics: Record<string, number | string | null>;
  in_kb: boolean; watched: boolean; issuer: string | null;
};
type Meta = { total: number; priced: number; as_of: string | null; refreshed_at: string | null; countries: { code: string; members: number; weight: number }[]; sectors: { name: string; members: number }[]; focus: string[] };

const COUNTRY: Record<string, string> = {
  CN: "China", IN: "India", TW: "Taiwan", HK: "Hong Kong", KR: "South Korea", SA: "Saudi Arabia", BR: "Brazil", ZA: "South Africa",
  MX: "Mexico", ID: "Indonesia", TH: "Thailand", MY: "Malaysia", TR: "Turkey", AE: "UAE", QA: "Qatar", KW: "Kuwait", PL: "Poland",
  PH: "Philippines", CL: "Chile", CO: "Colombia", EG: "Egypt", HU: "Hungary", CZ: "Czechia", SG: "Singapore", PE: "Peru",
};
const COLS: { key: string; label: string; tip: string; fmt: (v: number) => string }[] = [
  { key: "ret_1m", label: "1M", tip: "Price change over the last month (21 sessions), local currency.", fmt: (v) => `${v >= 0 ? "+" : ""}${v.toFixed(1)}%` },
  { key: "ret_3m", label: "3M", tip: "Price change over three months.", fmt: (v) => `${v >= 0 ? "+" : ""}${v.toFixed(1)}%` },
  { key: "ret_12m", label: "12M", tip: "Price change over one year.", fmt: (v) => `${v >= 0 ? "+" : ""}${v.toFixed(1)}%` },
  { key: "from_high", label: "vs high", tip: "Distance below the 52-week closing high.", fmt: (v) => `${v.toFixed(1)}%` },
  { key: "vol_3m", label: "Vol", tip: "Annualised volatility of daily returns over three months.", fmt: (v) => `${v.toFixed(0)}%` },
  { key: "pe", label: "P/E", tip: "Trailing price to earnings, from Yahoo Finance (largest names only).", fmt: (v) => v.toFixed(1) },
  { key: "div_yield", label: "Yield", tip: "Dividend yield, from Yahoo Finance (largest names only).", fmt: (v) => `${v.toFixed(1)}%` },
];
const RET_KEYS = new Set(["ret_1m", "ret_3m", "ret_12m"]);

export default function Universe() {
  const [meta, setMeta] = useState<Meta | null>(null);
  const [rows, setRows] = useState<Row[] | null>(null);
  const [total, setTotal] = useState(0);
  const [q, setQ] = useState("");
  const [country, setCountry] = useState("");
  const [sector, setSector] = useState("");
  const [sort, setSort] = useState("weight");
  const [desc, setDesc] = useState(true);
  const [priced, setPriced] = useState(true);
  const [focus, setFocus] = useState(false);
  const [page, setPage] = useState(0);
  const [msg, setMsg] = useState("");
  const [busy, setBusy] = useState<number | null>(null);
  const link = useBoxLink();
  const PER = 50;

  useEffect(() => { api<Meta>("/api/universe/meta").then(setMeta).catch((e) => setMsg(String(e))); }, []);
  useEffect(() => {
    const t = setTimeout(() => {
      const p = new URLSearchParams({ sort, desc_order: String(desc), priced: String(priced), focus: String(focus), limit: String(PER), offset: String(page * PER) });
      if (q) p.set("q", q);
      if (country) p.set("country", country);
      if (sector) p.set("sector", sector);
      api<{ total: number; items: Row[] }>(`/api/universe?${p}`).then((r) => { setRows(r.items); setTotal(r.total); }).catch((e) => setMsg(String(e)));
    }, 200);
    return () => clearTimeout(t);
  }, [q, country, sector, sort, desc, priced, focus, page]);
  useEffect(() => { setPage(0); }, [q, country, sector, sort, desc, priced, focus]);

  const sortBy = (k: string) => { if (sort === k) setDesc(!desc); else { setSort(k); setDesc(k !== "from_high" && k !== "vol_3m" && k !== "pe"); } };
  const track = async (r: Row) => {
    setBusy(r.id);
    try {
      const out = await api<{ name: string; issuer: string | null }>(`/api/universe/${r.id}/track`, { method: "POST", body: JSON.stringify({ role: "watch" }) });
      setMsg(`${out.name} is now on the watchlist as “watching”. News about it is collected from the next run; it has no exposure links yet, so it appears when named in the news.`);
      setRows((rs) => rs?.map((x) => (x.id === r.id ? { ...x, watched: true, in_kb: true, issuer: out.issuer } : x)) ?? rs);
    } catch (e) { setMsg(String(e)); } finally { setBusy(null); }
  };

  if (!meta) return msg ? <Toast msg={msg} /> : <Loading />;
  return (
    <>
      <PageHead back="/watchlists" crumbs={<><Link href="/watchlists">Watchlist</Link> / EM universe</>} title="EM universe" sub="Every stock in the S&P Emerging BMI (through the SPDR SPEM fund's daily holdings file), plus Korea's largest listings, which MSCI EM includes and S&P does not. Screen by country, momentum and valuation; track a name to start following its news." />
      <Toast msg={msg} />
      {meta.total === 0 ? (
        <div className="card empty">The universe is empty. It refreshes weekly, or run <span className="mono">uv run bsemc universe-refresh</span> in backend/.</div>
      ) : (
        <>
          <div className="stats">
            <Stat value={meta.total.toLocaleString()} label="Stocks" hint="All members of the holdings file, plus the hand-added Korean names." />
            <Stat value={meta.priced.toLocaleString()} label="With price metrics" hint="The largest names by index weight, with a confirmed Yahoo Finance symbol. Smaller names are listed without metrics." />
            <Stat value={meta.countries.length} label="Markets" />
            <Stat value={meta.as_of ?? "–"} label="Holdings as of" hint={`Metrics refreshed ${fmt(meta.refreshed_at) || "never"}. The universe rebuilds weekly.`} />
          </div>
          <div className="card">
            <div className="screener-filters">
              <input placeholder="Search name or code" value={q} onChange={(e) => setQ(e.target.value)} />
              <select value={country} onChange={(e) => setCountry(e.target.value)}>
                <option value="">All markets</option>
                {meta.countries.map((c) => <option key={c.code} value={c.code}>{COUNTRY[c.code] ?? c.code} · {c.members} ({c.weight.toFixed(1)}%)</option>)}
              </select>
              <select value={sector} onChange={(e) => setSector(e.target.value)}>
                <option value="">All sectors</option>
                {meta.sectors.map((x) => <option key={x.name} value={x.name}>{x.name} · {x.members}</option>)}
              </select>
              <label className="check-toggle"><input type="checkbox" checked={priced} onChange={() => setPriced(!priced)} /> Only names with metrics</label>
              {meta.focus.length > 0 && (
                <Tip text={`The club's focus markets: the countries of current holdings (${meta.focus.map((c) => COUNTRY[c] ?? c).join(", ")}). ${meta.focus.filter((c) => !meta.countries.some((x) => x.code === c)).map((c) => COUNTRY[c] ?? c).join(" and ") || "None"} ${meta.focus.filter((c) => !meta.countries.some((x) => x.code === c)).length ? "are not in the S&P Emerging BMI, so they have no members here." : ""}`}>
                  <button className={`focus-btn ${focus ? "on" : ""}`} onClick={() => setFocus(!focus)}>★ Focus markets</button>
                </Tip>
              )}
            </div>
            {!rows ? <Loading rows={4} /> : (
              <>
                <div className="table-wrap"><table className="screener">
                  <thead><tr>
                    <th>Company</th>
                    <th className="num sortable" onClick={() => sortBy("weight")}><Tip text="Weight in the index fund, a proxy for size in the EM universe.">Index wt</Tip>{sort === "weight" ? (desc ? " ↓" : " ↑") : ""}</th>
                    {COLS.map((c) => <th key={c.key} className="num sortable" onClick={() => sortBy(c.key)}><Tip text={c.tip}>{c.label}</Tip>{sort === c.key ? (desc ? " ↓" : " ↑") : ""}</th>)}
                    <th />
                  </tr></thead>
                  <tbody>{rows.map((r) => (
                    <tr key={r.id} {...link(r.issuer ? `/companies/${r.issuer}` : null)}>
                      <td>
                        <div style={{ fontWeight: 600 }}>{meta.focus.includes(r.country ?? "") && <span className="focus-star" title="Focus market">★ </span>}{r.name}</div>
                        <div className="small faint">{r.symbol ?? r.code} · {COUNTRY[r.country ?? ""] ?? r.country ?? "US-listed"}{r.sector ? ` · ${r.sector}` : ""}{r.source === "extra" ? " · added by hand" : ""}</div>
                      </td>
                      <td className="num mono">{r.weight ? `${r.weight.toFixed(2)}%` : "–"}</td>
                      {COLS.map((c) => {
                        const v = r.metrics[c.key];
                        return <td key={c.key} className={`num mono ${typeof v === "number" && RET_KEYS.has(c.key) ? (v >= 0 ? "up" : "down") : ""}`}>{typeof v === "number" ? c.fmt(v) : <span className="faint">–</span>}</td>;
                      })}
                      <td style={{ textAlign: "right" }}>
                        {r.watched ? <Badge value="ok" label="watching" dot />
                          : r.symbol_status === "ok" ? <button className="ghost" disabled={busy === r.id} onClick={() => track(r)}>{busy === r.id ? "Adding…" : "Track"}</button>
                          : <Tip text="No confirmed price symbol yet, so it cannot be tracked."><span className="small faint">no symbol</span></Tip>}
                      </td>
                    </tr>
                  ))}</tbody>
                </table></div>
                <div className="row" style={{ justifyContent: "space-between", marginTop: 12 }}>
                  <span className="small muted">{total.toLocaleString()} match{total === 1 ? "" : "es"} · page {page + 1} of {Math.max(1, Math.ceil(total / PER))}</span>
                  <div className="row">
                    <button disabled={page === 0} onClick={() => setPage(page - 1)}>Previous</button>
                    <button disabled={(page + 1) * PER >= total} onClick={() => setPage(page + 1)}>Next</button>
                  </div>
                </div>
              </>
            )}
          </div>
          <p className="small faint">Free data: index membership from State Street&apos;s public holdings file, prices and valuations from Yahoo Finance (unofficial; may lag). A research aid for the club, not investment advice. <Link href="/watchlists">Watchlist →</Link></p>
        </>
      )}
    </>
  );
}
