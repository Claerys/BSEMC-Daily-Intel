"use client";
import Link from "next/link";
import { useEffect, useState } from "react";
import { api, fmt } from "@/lib/api";
import { DeliveryBadge } from "@/lib/delivery";
import { useBoxLink } from "@/lib/nav";
import { Badge, HINTS, Loading, PageHead, Tip, Toast } from "@/lib/ui";

type DigestRow = { id: number; title: string; cadence: string; kind: "scheduled" | "manual" | "replay"; subject: string; status: string; day_kind: string; created_at: string; stats: Record<string, unknown>; approved_by: string | null };

const STATUS: [string, string][] = [
  ["preview", "a test run, never emailed"],
  ["assembled", "built at the scheduled time, waiting for approval"],
  ["approved", "signed off, ready to send"],
  ["sent", "emailed to the recipients"],
  ["expired", "left unsent for 36 hours; too old to send"],
];
const KIND: Record<string, string> = { manual: "manual run", replay: "replay" };

export default function Digests() {
  const [rows, setRows] = useState<DigestRow[] | null>(null);
  const [err, setErr] = useState("");
  const [tests, setTests] = useState(false);
  const link = useBoxLink();
  useEffect(() => {
    api<DigestRow[]>("/api/digests").then(setRows).catch((e) => setErr(String(e)));
    try { setTests(localStorage.getItem("bsemc-show-tests") === "1"); } catch { /* storage unavailable */ }
  }, []);
  const toggle = () => { const v = !tests; setTests(v); try { localStorage.setItem("bsemc-show-tests", v ? "1" : "0"); } catch { /* ignore */ } };
  const isTest = (d: DigestRow) => d.kind !== "scheduled" || d.status === "preview";
  const shown = rows?.filter((d) => tests || !isTest(d)) ?? [];
  const hidden = (rows?.length ?? 0) - shown.length;
  return (
    <>
      <PageHead eyebrow="Research output" title="Briefings" sub="One briefing per scheduled day. Open one to read its items, check the email and sign it off.">
        <DeliveryBadge />
        <Link href="/quality" className="btn">Quality</Link>
      </PageHead>
      <Toast msg={err} />
      {!rows && !err && <Loading />}
      {rows && (
        <div className="card">
          <div className="card-head">
            <div className="legend">{STATUS.map(([k, v]) => <span key={k}><Badge value={k} dot /> {v}</span>)}</div>
            <label className="check-toggle"><input type="checkbox" checked={tests} onChange={toggle} /> Show test runs{!tests && hidden > 0 ? ` (${hidden})` : ""}</label>
          </div>
          {shown.length === 0 ? <div className="empty">No scheduled briefings yet.{hidden > 0 ? " Switch on “Show test runs” to see previews and replays." : ""}</div> : (
            <div className="table-wrap"><table>
              <thead><tr><th>Briefing</th><th>Status</th><th><Tip text={HINTS.day}>Day</Tip></th><th className="num"><Tip text="Events considered for this briefing's window.">Events</Tip></th><th className="num">Items</th><th>Built</th></tr></thead>
              <tbody>{shown.map((d) => (
                <tr key={d.id} {...link(`/digests/${d.id}`)}>
                  <td>
                    <span style={{ fontWeight: 600 }}>{d.title}</span>
                    {d.cadence === "monthly" && <> <span className="kind-tag monthly">monthly report</span></>}
                    {isTest(d) && <> <span className="kind-tag">{KIND[d.kind] ?? "preview"}</span></>}
                    {d.approved_by && <div className="small faint">approved by {d.approved_by}</div>}
                  </td>
                  <td><Badge value={d.status} dot /></td>
                  <td><Badge value={d.day_kind} /></td>
                  <td className="num">{String(d.stats.events ?? "")}</td>
                  <td className="num">{String(d.stats.selected ?? "")}</td>
                  <td className="small muted">{fmt(d.created_at)}</td>
                </tr>
              ))}</tbody>
            </table></div>
          )}
        </div>
      )}
    </>
  );
}
