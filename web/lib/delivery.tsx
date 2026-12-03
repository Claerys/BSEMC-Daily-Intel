"use client";
import { useEffect, useState } from "react";
import { api, fmt } from "@/lib/api";
import { Badge, Tip } from "@/lib/ui";
import { askWho, useWho } from "@/lib/who";

export type Delivery = { watchlist_id: number; auto_send: boolean; forced_by_env: boolean; changed_by: string | null; changed_at: string | null; transport: string; mail_from: string; active_recipients: number };
const TRANSPORT: Record<string, string> = { resend: "Email: Resend", smtp: "Email: SMTP", outbox: "Email: not set up (saved to outbox)" };

export function useDelivery(watchlistId = 1) {
  const [d, setD] = useState<Delivery | null>(null);
  const reload = () => api<Delivery>(`/api/watchlists/${watchlistId}/delivery`).then(setD).catch(() => {});
  useEffect(() => { reload(); }, [watchlistId]);
  return { d, setD, reload };
}

/** Small status badge, for page headers. */
export function DeliveryBadge() {
  const { d } = useDelivery();
  if (!d) return null;
  return d.auto_send ? <Badge value="ok" label="Full auto: sends at schedule" dot /> : <Badge value="info" label="Human approval" dot />;
}

/** Human approval or full auto. Lives at the top of Recipients, where schedules and recipients are managed. */
export function DeliveryMode({ onMsg }: { onMsg: (m: string) => void }) {
  const { d, setD } = useDelivery();
  const who = useWho();
  const [busy, setBusy] = useState(false);
  const [confirming, setConfirming] = useState(false);
  if (!d) return <div className="card"><div className="skeleton" style={{ width: "60%" }} /></div>;
  const set = async (auto: boolean) => {
    if (auto === d.auto_send) { setConfirming(false); return; }
    if (!who) { askWho("Changing the delivery mode is recorded. Which name should it be recorded under?"); return; }
    if (auto && !confirming) { setConfirming(true); return; }
    setBusy(true);
    try {
      setD(await api<Delivery>(`/api/watchlists/${d.watchlist_id}/delivery`, { method: "PUT", body: JSON.stringify({ auto_send: auto, by: who }) }));
      onMsg(auto ? "Full auto is on: the next scheduled briefing sends itself." : "Human approval is back on: each briefing waits for sign-off.");
      setConfirming(false);
    } catch (e) { onMsg(String(e)); } finally { setBusy(false); }
  };
  const emailHint = d.transport === "outbox"
    ? "Email is not set up yet, so sent briefings are saved as .eml files in var/outbox. To send real email, set BSEMC_RESEND_API_KEY and BSEMC_MAIL_FROM in backend/.env and restart (make up)."
    : `Sending through ${d.transport === "resend" ? "Resend" : "SMTP"} from ${d.mail_from}.`;
  return (
    <div className={`card mode-card ${d.auto_send ? "auto" : ""}`}>
      <div>
        <div className="row" style={{ justifyContent: "space-between", alignItems: "flex-start" }}>
          <div>
            <h3 style={{ margin: 0 }}>Delivery mode</h3>
            <h2 style={{ margin: "4px 0 0" }}>{d.auto_send ? "Full auto: briefings send themselves" : "Human approval: someone signs off each briefing"}</h2>
          </div>
          <div className="seg mode-seg" role="radiogroup" aria-label="Delivery mode">
            <button role="radio" aria-checked={!d.auto_send} className={!d.auto_send ? "on" : ""} disabled={busy || d.forced_by_env} onClick={() => set(false)}>Human approval</button>
            <button role="radio" aria-checked={d.auto_send} className={d.auto_send ? "on" : ""} disabled={busy || d.forced_by_env} onClick={() => set(true)}>Full auto</button>
          </div>
        </div>
        <p className="muted" style={{ margin: "10px 0 0" }}>
          {d.auto_send
            ? "At each recipient's scheduled time the briefing is assembled and sent straight away. Nobody reviews it first; it is logged as approved by \"auto\"."
            : "At the scheduled time the briefing is assembled and waits under Briefings. Someone approves it, then sends it. Unsent briefings expire after 36 hours."}
        </p>
        {confirming && (
          <div className="notice">
            Full auto sends briefings under BSEMC&apos;s name without anyone reading them first. The club rule is human sign-off, so only switch this on once you trust the output.
            <div className="row" style={{ marginTop: 10 }}>
              <button className="primary" disabled={busy} onClick={() => set(true)}>Turn on full auto</button>
              <button className="ghost" onClick={() => setConfirming(false)}>Cancel</button>
            </div>
          </div>
        )}
        <div className="modes">
          <Tip text={emailHint}><Badge value={d.transport === "outbox" ? "warn" : "ok"} label={TRANSPORT[d.transport] ?? d.transport} dot /></Tip>
          <Badge value={d.active_recipients ? "ok" : "warn"} label={`${d.active_recipients} active recipient${d.active_recipients === 1 ? "" : "s"}`} dot />
          {d.changed_by && <span className="small faint">Last changed by {d.changed_by}, {fmt(d.changed_at)}</span>}
        </div>
        {d.transport === "outbox" && <p className="small muted" style={{ margin: "10px 0 0" }}>{emailHint}</p>}
        {d.forced_by_env && <div className="notice">BSEMC_REQUIRE_APPROVAL=false is set on the server, so full auto is forced on regardless of this setting.</div>}
        {d.auto_send && (d.transport === "outbox" || !d.active_recipients) && <div className="notice">Full auto is on, but {d.transport === "outbox" ? "email is not configured, so briefings only go to the outbox folder" : "no recipient is active"}.</div>}
      </div>
    </div>
  );
}
