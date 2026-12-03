"use client";
import Link from "next/link";
import { usePathname, useRouter } from "next/navigation";
import { useEffect, useState, type ReactNode } from "react";
import { InfoButton } from "./info";
import { useBoxLink } from "./nav";

const I = {
  home: <path d="M3 10.5 12 3l9 7.5V20a1 1 0 0 1-1 1h-5v-6H9v6H4a1 1 0 0 1-1-1z" />,
  digest: <><path d="M4 5h16v14H4z" /><path d="m4 6 8 6 8-6" /></>,
  list: <><path d="M8 6h12M8 12h12M8 18h12" /><circle cx="4" cy="6" r="1" /><circle cx="4" cy="12" r="1" /><circle cx="4" cy="18" r="1" /></>,
  people: <><circle cx="9" cy="8" r="3.5" /><path d="M2.5 20c.8-3.6 3.4-5.5 6.5-5.5s5.7 1.9 6.5 5.5" /><path d="M16 4.6a3.5 3.5 0 0 1 0 6.8M18 14.7c1.8.6 3 2.4 3.5 5.3" /></>,
  sun: <><circle cx="12" cy="12" r="4" /><path d="M12 2v2M12 20v2M4.9 4.9l1.4 1.4M17.7 17.7l1.4 1.4M2 12h2M20 12h2M4.9 19.1l1.4-1.4M17.7 6.3l1.4-1.4" /></>,
  moon: <path d="M20 14.5A8 8 0 0 1 9.5 4a8 8 0 1 0 10.5 10.5z" />,
  globe: <><circle cx="12" cy="12" r="9" /><path d="M3 12h18M12 3c2.6 2.6 3.8 5.6 3.8 9s-1.2 6.4-3.8 9c-2.6-2.6-3.8-5.6-3.8-9S9.4 5.6 12 3z" /></>,
  back: <path d="M15 5l-7 7 7 7" />,
  out: <><path d="M15 4h4a1 1 0 0 1 1 1v14a1 1 0 0 1-1 1h-4" /><path d="M10 17l-5-5 5-5M5 12h11" /></>,
};
export function Icon({ name }: { name: keyof typeof I }) {
  return <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" strokeLinejoin="round" aria-hidden>{I[name]}</svg>;
}

const NAV: { href: string; label: string; icon: keyof typeof I }[] = [
  { href: "/", label: "Overview", icon: "home" },
  { href: "/watchlists", label: "Watchlist", icon: "list" },
  { href: "/subscriptions", label: "Recipients", icon: "people" },
  { href: "/digests", label: "Briefings", icon: "digest" },
];

const NAV_KEY = "bsemc-nav-depth";

export function Rail() {
  const path = usePathname();
  useEffect(() => {
    try { sessionStorage.setItem(NAV_KEY, String(Number(sessionStorage.getItem(NAV_KEY) ?? 0) + 1)); } catch { /* storage unavailable */ }
  }, [path]);
  return (
    <nav className="rail" aria-label="Main">
      {NAV.map((n) => {
        const on = n.href === "/" ? path === "/" : path.startsWith(n.href) || (n.href === "/digests" && (path.startsWith("/events") || path.startsWith("/quality"))) || (n.href === "/watchlists" && (path.startsWith("/companies") || path.startsWith("/universe")));
        return <Link key={n.href} href={n.href} className={on ? "on" : ""} aria-current={on ? "page" : undefined}><span className="ic"><Icon name={n.icon} /></span>{n.label}</Link>;
      })}
      <span className="grow" />
      <InfoButton variant="rail" />
      <span className="ver">Flagship<br />ONE</span>
    </nav>
  );
}

export function ThemeToggle() {
  const [theme, setTheme] = useState<"dark" | "light">("dark");
  useEffect(() => { setTheme(document.documentElement.dataset.theme === "light" ? "light" : "dark"); }, []);
  const flip = () => {
    const next = theme === "dark" ? "light" : "dark";
    document.documentElement.dataset.theme = next;
    try { localStorage.setItem("bsemc-theme", next); } catch { /* storage unavailable */ }
    setTheme(next);
  };
  return <button className="hbtn" onClick={flip} aria-label={`Switch to ${theme === "dark" ? "light" : "dark"} theme`} title="Theme"><Icon name={theme === "dark" ? "sun" : "moon"} /></button>;
}

export function SignOut() {
  const out = async () => {
    await fetch("/api/auth/logout", { method: "POST", credentials: "same-origin" }).catch(() => undefined);
    window.location.href = "/login";
  };
  return <button className="hbtn" onClick={out} aria-label="Sign out" title="Sign out"><Icon name="out" /></button>;
}

const TONE: Record<string, string> = {
  preview: "violet", assembled: "warn", approved: "info", sent: "ok", expired: "",
  primary_confirmed: "ok", well_sourced: "info", unverified: "warn", disputed: "bad", retracted: "bad",
  useful: "ok", irrelevant: "bad", duplicate: "warn", misinterpreted: "violet",
  quiet: "green", normal: "", busy: "warn", holdings: "green", macro: "info", opportunities: "violet", watching: "warn",
  ok: "ok", partial: "warn", failed: "bad", running: "info", succeeded: "ok", warn: "warn", info: "info", bad: "bad",
  positive: "ok", negative: "bad", mixed: "warn", unclear: "",
};
const PRETTY: Record<string, string> = { primary_confirmed: "Confirmed", well_sourced: "Well-sourced", unverified: "Unverified", disputed: "Disputed" };

export function Badge({ value, label, dot }: { value: string; label?: string; dot?: boolean }) {
  return <span className={`badge ${TONE[value] ?? ""} ${dot ? "dot" : ""}`}>{label ?? PRETTY[value] ?? value.replace(/_/g, " ")}</span>;
}

export const HINTS = {
  score: "Overall score from 0 to 1: relevance, materiality, evidence and the other dimensions, weighted by the active scoring profile. Items need about 0.55 to be included.",
  holdings: "About a holding directly, or reaching one through a strong exposure path.",
  macro: "A macro or policy development (rates, trade, commodities) that reaches the portfolio indirectly.",
  watching: "Weaker or single-source: worth knowing, not yet worth acting on.",
  opportunities: "Not about a holding, but relevant to the portfolio's themes.",
  thread: "Other events about the same development were folded into this one instead of being listed separately.",
  sources: "Independent publishers. Syndicated copies of the same wire report count once.",
  direction: "(+) likely positive, (-) likely negative, no sign: direction unclear. From the exposure path, not a forecast.",
  day: "Quiet: nothing passed the thresholds. Normal: a usual day. Busy: more items qualified than the briefing allows, so the weakest were left out.",
} as const;

export function Score({ value }: { value: number }) {
  const pct = Math.max(0, Math.min(1, value)) * 100;
  return <span className="score tip has-plain" tabIndex={0} data-tip={HINTS.score}><span className="bar"><i style={{ width: `${pct}%` }} /></span>{value.toFixed(2)}</span>;
}

/** "← Back": the previous page inside the admin, or `fallback` when the page was opened directly. */
export function BackButton({ fallback }: { fallback: string }) {
  const router = useRouter();
  const back = () => {
    let depth = 0;
    try { depth = Number(sessionStorage.getItem(NAV_KEY) ?? 0); } catch { /* storage unavailable */ }
    if (depth > 1 && window.history.length > 1) router.back();
    else router.push(fallback);
  };
  return <button className="back-btn" onClick={back} aria-label="Back"><Icon name="back" /> Back</button>;
}

export function PageHead({ title, sub, crumbs, eyebrow, back, children }: { title: ReactNode; sub?: ReactNode; crumbs?: ReactNode; eyebrow?: string; back?: string; children?: ReactNode }) {
  return (
    <div className="page-head">
      <div>
        {(back || crumbs) && <div className="crumbs">{back && <BackButton fallback={back} />}{crumbs && <span>{crumbs}</span>}</div>}
        {eyebrow && <div className="eyebrow">{eyebrow}</div>}
        <h1>{title}</h1>
        {sub && <p>{sub}</p>}
      </div>
      {children && <div className="row">{children}</div>}
    </div>
  );
}

export function Stat({ value, label, hint, href, onOpen, active }: { value: ReactNode; label: string; hint?: string; href?: string; onOpen?: () => void; active?: boolean }) {
  const link = useBoxLink()(href, onOpen ? { onOpen } : {});
  return (
    <div {...link} className={`stat ${link.className ?? ""} ${active ? "active" : ""}`}>
      <div className="v">{value}</div><div className="k">{label}{hint && <> <Tip text={hint} /></>}</div>
    </div>
  );
}

/** A hover / focus explanation. With children, the children get a dotted underline; without, a small "?" mark. */
export function Tip({ text, children }: { text: string; children?: ReactNode }) {
  return (
    <span className={`tip ${children ? "has-text" : "mark"}`} tabIndex={0} data-tip={text} aria-label={children ? undefined : text}>
      {children ?? "?"}
    </span>
  );
}

export function Loading({ rows = 4 }: { rows?: number }) {
  return <div className="card" style={{ display: "grid", gap: 12 }}>{Array.from({ length: rows }, (_, i) => <div key={i} className="skeleton" style={{ width: `${90 - i * 12}%` }} />)}</div>;
}

export function Toast({ msg }: { msg: string }) {
  if (!msg) return null;
  const bad = /error|fail|not reachable|unknown|ambiguous|409|422|404/i.test(msg);
  return <div className={`toast ${bad ? "bad" : ""}`} role="status">{msg}</div>;
}
