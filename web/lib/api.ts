// Same origin: Next rewrites /api to the FastAPI service (next.config.ts), so the session cookie applies.
export const API = "";
/** The club's home time zone (Milan); every time in the admin is shown in it. */
export const CLUB_TZ = process.env.NEXT_PUBLIC_CLUB_TIMEZONE ?? "Europe/Rome";

export async function api<T>(path: string, init?: RequestInit): Promise<T> {
  const r = await fetch(`${API}${path}`, {
    ...init,
    headers: { "content-type": "application/json", ...(init?.headers ?? {}) },
    credentials: "same-origin",
    cache: "no-store",
  });
  const body = await r.json().catch(() => ({}));
  if (r.status === 401 && typeof window !== "undefined" && !path.startsWith("/api/auth/")) {
    window.location.href = `/login?next=${encodeURIComponent(window.location.pathname)}`;
  }
  if (!r.ok) {
    const detail = (body as { detail?: unknown }).detail ?? body;
    throw new Error(typeof detail === "string" ? detail : JSON.stringify(detail));
  }
  return body as T;
}

export function fmt(ts?: string | null): string {
  if (!ts) return "";
  // One format everywhere: "3 Dec, 01:18", 24-hour, in the club's time zone (Milan).
  return new Date(ts).toLocaleString("en-GB", { day: "numeric", month: "short", hour: "2-digit", minute: "2-digit", hourCycle: "h23", timeZone: CLUB_TZ });
}

/** A publisher name the reader can read; names in other scripts fall back to the web address. */
export function publisherLabel(name?: string | null, domain?: string | null): string {
  if (name && /[a-z]/i.test(name)) {
    const short = name.split(/\s[-|–—:]\s/)[0].trim(); // drop feed slogans ("ABC News - Breaking News, ...")
    return short.length <= 40 ? short : `${short.slice(0, 39).trimEnd()}…`;
  }
  return domain || name || "";
}
