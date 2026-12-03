"use client";
import { useEffect, useState } from "react";
import { api } from "@/lib/api";
import { Badge, Icon, Loading, PageHead, Toast } from "@/lib/ui";
import { useBoxLink } from "@/lib/nav";

type Item = { id: number; name: string; mic: string; code: string; kind: string; role: string; weight: number | null; issuer: string | null };
type WL = { id: number; slug: string; name: string; items: Item[] };
type Cand = { id: number; name: string; mic: string; code: string; currency: string };
type Exch = { mic: string; securities: number };

// Exchange codes (ISO 10383 MICs) a reader would not know by heart.
const EXCHANGES: Record<string, string> = {
  XHKG: "Hong Kong", XTAI: "Taiwan", XKRX: "Korea", XBOM: "India (BSE)", XNSE: "India (NSE)", XASX: "Australia",
  XJSE: "Johannesburg", XSTC: "Ho Chi Minh City", XHNX: "Hanoi", XNYS: "New York (NYSE)", XNAS: "Nasdaq",
  ARCX: "NYSE Arca (ETFs)", XLIM: "Lima", XSGO: "Santiago", BVMF: "São Paulo", XMEX: "Mexico", XSHG: "Shanghai",
  XSHE: "Shenzhen", XIDX: "Indonesia", XKLS: "Malaysia", XBKK: "Thailand", XPHS: "Philippines", XLON: "London",
};
const ROLES: [string, string][] = [["holding", "Holding"], ["watch", "Watching"], ["benchmark", "Benchmark"]];

export default function Watchlists() {
  const [wls, setWls] = useState<WL[] | null>(null);
  const [code, setCode] = useState("");
  const [mic, setMic] = useState("");
  const [cands, setCands] = useState<Cand[] | null>(null);
  const [msg, setMsg] = useState("");
  const [role, setRole] = useState("holding");
  const [exch, setExch] = useState<Exch[]>([]);
  const [confirm, setConfirm] = useState<number | null>(null);
  const link = useBoxLink();
  const [uni, setUni] = useState<{ total: number; markets: number } | null>(null);
  useEffect(() => { api<{ total: number; countries: unknown[] }>("/api/universe/meta").then((m) => setUni({ total: m.total, markets: m.countries.length })).catch(() => {}); }, []);
  const [report, setReport] = useState<Record<string, string[]> | null>(null);
  const importFile = async (wl: number, file: File | undefined, replace: boolean) => {
    if (!file) return;
    try {
      const r = await api<Record<string, string[]>>(`/api/watchlists/${wl}/import`, { method: "POST", body: JSON.stringify({ csv: await file.text(), replace }) });
      setReport(r); load();
    } catch (e) { setMsg(String(e)); }
  };
  useEffect(() => { api<Exch[]>("/api/securities/exchanges").then(setExch).catch(() => {}); }, []);
  const load = () => api<WL[]>("/api/watchlists").then(setWls).catch((e) => setMsg(String(e)));
  useEffect(() => { load(); }, []);
  const check = async () => { try { setCands(await api<Cand[]>(`/api/securities/resolve?code=${encodeURIComponent(code)}${mic ? `&mic=${encodeURIComponent(mic)}` : ""}`)); } catch (e) { setMsg(String(e)); } };
  const add = async (wl: number, pickMic: string) => {
    try { await api(`/api/watchlists/${wl}/items`, { method: "POST", body: JSON.stringify({ code, mic: pickMic, role }) }); setMsg(`Added ${code} (${EXCHANGES[pickMic] ?? pickMic}) as ${ROLES.find((r) => r[0] === role)?.[1].toLowerCase()}. It shows up in briefings from the next run.`); setCode(""); setMic(""); setCands(null); load(); }
    catch (e) { setMsg(String(e)); }
  };
  const remove = async (wl: number, item: Item) => {
    if (confirm !== item.id) { setConfirm(item.id); setTimeout(() => setConfirm((c) => (c === item.id ? null : c)), 4000); return; }
    setConfirm(null);
    await api(`/api/watchlists/${wl}/items/${item.id}`, { method: "DELETE" }); setMsg(`Removed ${item.code}. Past briefings stay explainable.`); load(); };
  if (!wls) return msg ? <Toast msg={msg} /> : <Loading />;
  return (
    <>
      <PageHead eyebrow="Portfolio" title="Watchlist" sub="What the briefings track. Click a row for that company's timeline. Holdings drive relevance; watching and benchmark names add context. A ticker is always paired with its exchange: HVN is Vietnam Airlines in Ho Chi Minh City and Harvey Norman in Sydney." />
      <Toast msg={msg} />
      {wls.map((wl) => (
        <div className="grid-2" key={wl.id} >
          <div className="card">
            <div className="card-head"><h2>{wl.name}</h2><span className="small muted">{wl.items.length} securities</span></div>
            <div className="table-wrap"><table>
              <thead><tr><th>Security</th><th>Code</th><th>Type</th><th>Role</th><th /></tr></thead>
              <tbody>{wl.items.map((i) => (
                <tr key={i.id} {...link(i.issuer ? `/companies/${i.issuer}` : null)}>
                  <td style={{ fontWeight: 600 }}>{i.name}</td>
                  <td><span className="mono">{i.code}</span><div className="small faint">{EXCHANGES[i.mic] ?? i.mic}</div></td>
                  <td className="muted">{i.kind}</td>
                  <td><Badge value={i.role === "holding" ? "holdings" : i.role === "watch" ? "watching" : i.role} label={ROLES.find((r) => r[0] === i.role)?.[1] ?? i.role} /></td>
                  <td style={{ textAlign: "right" }}><button className={`ghost danger ${confirm === i.id ? "confirming" : ""}`} onClick={() => remove(wl.id, i)}>{confirm === i.id ? "Click again to remove" : "Remove"}</button></td>
                </tr>
              ))}</tbody>
            </table></div>
          </div>
          <div style={{ alignSelf: "start", minWidth: 0 }}>
          <div className="card">
            <div className="card-head"><h3>Add a security</h3></div>
            <p className="small muted" style={{ margin: "0 0 12px" }}>Only securities already in the club&apos;s knowledge base can be added, because each needs its names and exposures (what drives its revenue) for briefings to link news to it.</p>
            <div style={{ display: "grid", gap: 10 }}>
              <div className="field"><label>Ticker or code</label><input placeholder="e.g. HVN, 2330, BHP" value={code} onChange={(e) => { setCode(e.target.value); setCands(null); }} onKeyDown={(e) => e.key === "Enter" && code && check()} /></div>
              <div className="field"><label>Exchange</label><select value={mic} onChange={(e) => { setMic(e.target.value); setCands(null); }}>
                <option value="">Any exchange</option>
                {exch.map((x) => <option key={x.mic} value={x.mic}>{EXCHANGES[x.mic] ?? x.mic} ({x.mic})</option>)}
              </select></div>
              <div className="field"><label>Role</label><select value={role} onChange={(e) => setRole(e.target.value)}>{ROLES.map(([v, l]) => <option key={v} value={v}>{l}</option>)}</select></div>
              <button className="primary" onClick={check} disabled={!code}>Look up</button>
            </div>
            <div className="csv-box">
              <h3>The club&apos;s ticker file</h3>
              <p className="small muted">Import or export <span className="mono">tickers.csv</span> in the format of the club repo: <span className="mono">ticker,exchange,name,role</span>. Weights are never exported.</p>
              <div className="row">
                <label className="btn file-btn">Import CSV<input type="file" accept=".csv,text/csv" onChange={(e) => { importFile(wl.id, e.target.files?.[0], false); e.target.value = ""; }} /></label>
                <a className="btn" href={`/api/watchlists/${wl.id}/export.csv`}>Export CSV</a>
              </div>
              {report && (
                <div className="import-report small">
                  {(["added", "updated", "removed", "unknown", "invalid"] as const).map((k) => report[k]?.length ? (
                    <div key={k}><b className={k === "unknown" || k === "invalid" ? "err" : ""}>{k}</b>: {report[k].join("; ")}</div>
                  ) : null)}
                  {report.unknown?.length > 0 && <div className="muted">Unknown securities need their names and exposures in the knowledge base first.</div>}
                  {Object.values(report).every((v) => v.length === 0) && <div className="muted">Nothing changed.</div>}
                </div>
              )}
            </div>
            {cands && cands.length === 0 && <div className="empty small" style={{ marginTop: 12 }}>Not in the knowledge base yet. Add it with its names and exposures to <span className="mono">data/registry/knowledge.yaml</span>, then run <span className="mono">uv run bsemc sync-registry</span>. Ask in the club if you are unsure how.</div>}
            {cands && cands.length > 1 && <p className="small" style={{ color: "var(--warn)", marginBottom: 0 }}>This code exists on {cands.length} exchanges. Pick the right listing:</p>}
            {cands && cands.length > 0 && (
              <div style={{ display: "grid", gap: 8, marginTop: 10 }}>{cands.map((c) => (
                <div key={c.id} className="item" style={{ gridTemplateColumns: "minmax(0,1fr) auto", padding: 10 }}>
                  <div><div className="title">{c.name}</div><div className="meta"><span className="mono">{c.mic}:{c.code}</span><span>· {c.currency}</span></div></div>
                  <div className="side"><button onClick={() => add(wl.id, c.mic)}>Add</button></div>
                </div>
              ))}</div>
            )}
          </div>
          <div {...link("/universe")} className="card universe-card box-link">
            <span className="globe"><Icon name="globe" /></span>
            <div>
              <h3>EM universe</h3>
              <p className="small muted">{uni ? `${uni.total.toLocaleString()} emerging-market stocks across ${uni.markets} markets.` : "Every emerging-market stock."} Screen by market, momentum and valuation, then Track a name to add it here.</p>
            </div>
            <span className="arrow" aria-hidden>→</span>
          </div>
          </div>
        </div>
      ))}
    </>
  );
}
