"use client";
import { useEffect, useState } from "react";
import { api } from "@/lib/api";
import { DeliveryMode } from "@/lib/delivery";
import { Badge, Loading, PageHead, Toast } from "@/lib/ui";
import { useBoxLink } from "@/lib/nav";

type Sub = { id: number; email: string; name: string | null; watchlist_id: number; cadence: string; send_time: string; timezone: string; weekday: number | null; active: boolean };
const DAYS = ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"];
const isPlaceholder = (e: string) => /@example\.(org|com)$/.test(e);

function useZones(): string[] {
  const [z, setZ] = useState<string[]>(["Europe/Rome"]);
  useEffect(() => {
    try {
      const all = (Intl as unknown as { supportedValuesOf?: (k: string) => string[] }).supportedValuesOf?.("timeZone");
      if (all?.length) setZ(Array.from(new Set(["Europe/Rome", "Asia/Hong_Kong", ...all])));
    } catch { /* older browser: keep the default */ }
  }, []);
  return z;
}

export default function Subscriptions() {
  const [subs, setSubs] = useState<Sub[] | null>(null);
  const [f, setF] = useState({ email: "", name: "", watchlist_id: 1, cadence: "daily", send_time: "07:30", timezone: "Europe/Rome", weekday: 0 });
  const [msg, setMsg] = useState("");
  const zones = useZones();
  const link = useBoxLink();
  const edit = (s: Sub) => {
    setF({ email: s.email, name: s.name ?? "", watchlist_id: s.watchlist_id, cadence: s.cadence, send_time: s.send_time, timezone: s.timezone, weekday: s.weekday ?? 0 });
    setMsg(`Editing ${s.email}: change the schedule on the right and save.`);
  };
  const load = () => api<Sub[]>("/api/subscriptions").then(setSubs).catch((e) => setMsg(String(e)));
  useEffect(() => { load(); }, []);
  const add = async () => {
    try { await api("/api/subscriptions", { method: "POST", body: JSON.stringify({ ...f, weekday: f.cadence === "weekly" ? f.weekday : null }) }); setMsg(`Saved ${f.email}.`); load(); }
    catch (e) { setMsg(String(e)); }
  };
  if (!subs) return msg ? <Toast msg={msg} /> : <Loading />;
  return (
    <>
      <PageHead eyebrow="Delivery" title="Recipients" sub="Who receives briefings and when, and whether a person signs off each one before it goes out." />
      <Toast msg={msg} />
      <DeliveryMode onMsg={setMsg} />
      <div className="grid-2" >
        <div className="card">
          <div className="card-head"><h3>Recipients and schedules</h3><span className="small muted">{subs.filter((s) => s.active).length} active</span></div>
          {subs.length === 0 ? <div className="empty">No recipients yet.</div> : (
            <div className="table-wrap"><table>
              <thead><tr><th>Recipient</th><th>Schedule</th><th>Status</th><th /></tr></thead>
              <tbody>{subs.map((s) => (
                <tr key={s.id} {...link(null, { onOpen: () => edit(s) })} title="Edit this recipient">
                  <td><div style={{ fontWeight: 600 }}>{s.name || s.email}{isPlaceholder(s.email) && <> <Badge value="warn" label="placeholder" /></>}</div>{s.name && <div className="small faint">{s.email}</div>}</td>
                  <td><div>{s.cadence === "monthly" ? "monthly report, 1st of the month" : s.cadence}{s.cadence === "weekly" ? ` · ${DAYS[s.weekday ?? 0]}` : ""} at {s.send_time}</div><div className="small faint">{s.timezone}</div></td>
                  <td><Badge value={s.active ? "ok" : "failed"} label={s.active ? "active" : "paused"} dot /></td>
                  <td style={{ textAlign: "right" }}>{s.active
                    ? <button className="ghost danger" onClick={async () => { await api(`/api/subscriptions/${s.id}`, { method: "DELETE" }); load(); }}>Pause</button>
                    : <button className="ghost" onClick={async () => { await api("/api/subscriptions", { method: "POST", body: JSON.stringify({ email: s.email, name: s.name, watchlist_id: s.watchlist_id, cadence: s.cadence, send_time: s.send_time, timezone: s.timezone, weekday: s.weekday }) }); setMsg(`Resumed ${s.email}.`); load(); }}>Resume</button>}</td>
                </tr>
              ))}</tbody>
            </table></div>
          )}
        </div>
        <div className="card" style={{ alignSelf: "start" }}>
          <div className="card-head"><h3>Add or update</h3></div>
          <div style={{ display: "grid", gap: 10 }}>
            <div className="field"><label>Email</label><input type="email" placeholder="name@club.org" value={f.email} onChange={(e) => setF({ ...f, email: e.target.value })} /></div>
            <div className="field"><label>Name</label><input placeholder="optional" value={f.name} onChange={(e) => setF({ ...f, name: e.target.value })} /></div>
            <div className="form-row">
              <div className="field"><label>Cadence</label><select value={f.cadence} onChange={(e) => setF({ ...f, cadence: e.target.value })}><option value="daily">daily</option><option value="weekly">weekly</option><option value="monthly">monthly report</option></select></div>
              {f.cadence === "weekly" && <div className="field"><label>Day</label><select value={f.weekday} onChange={(e) => setF({ ...f, weekday: Number(e.target.value) })}>{DAYS.map((d, i) => <option key={d} value={i}>{d}</option>)}</select></div>}
              <div className="field"><label>Local time</label><input type="time" value={f.send_time} onChange={(e) => setF({ ...f, send_time: e.target.value })} /></div>
            </div>
            <div className="field"><label>Timezone</label><select value={f.timezone} onChange={(e) => setF({ ...f, timezone: e.target.value })}>{zones.map((z) => <option key={z} value={z}>{z === "Europe/Rome" ? "Europe/Rome (Milan)" : z.replace(/_/g, " ")}</option>)}</select></div>
            <p className="small muted" style={{ margin: 0 }}>Saving an email that already exists updates its schedule. The briefing is built at this local time and then waits for approval, unless full auto is on.</p>
            <button className="primary" onClick={add} disabled={!f.email}>Save recipient</button>
          </div>
        </div>
      </div>
    </>
  );
}
