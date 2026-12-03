"use client";
import { Suspense, useEffect, useState, type FormEvent } from "react";
import { useSearchParams } from "next/navigation";
import { api } from "@/lib/api";

function LoginForm() {
  const params = useSearchParams();
  const [username, setUsername] = useState("");
  const [password, setPassword] = useState("");
  const [msg, setMsg] = useState("");
  const [busy, setBusy] = useState(false);
  const [configured, setConfigured] = useState(true);

  useEffect(() => {
    api<{ configured: boolean; user: string | null }>("/api/auth/me")
      .then((m) => { setConfigured(m.configured); if (m.user) window.location.replace(params.get("next") || "/"); })
      .catch(() => setMsg("API not reachable."));
  }, [params]);

  const submit = async (e: FormEvent) => {
    e.preventDefault();
    setBusy(true); setMsg("");
    try {
      await api("/api/auth/login", { method: "POST", body: JSON.stringify({ username, password }) });
      const next = params.get("next") || "/";
      window.location.replace(next.startsWith("/") && !next.startsWith("//") ? next : "/");
    } catch (err) {
      setMsg(err instanceof Error ? err.message : String(err));
      setBusy(false);
    }
  };

  return (
    <form className="login-card" onSubmit={submit}>
      <img src="/bsemc-logo.png" alt="" width={48} height={48} />
      <h1>Sign in</h1>
      <p className="muted">BSEMC research engine admin</p>
      {configured ? (
        <>
          <label>Username<input autoComplete="username" value={username} onChange={(e) => setUsername(e.target.value)} required autoFocus /></label>
          <label>Password<input type="password" autoComplete="current-password" value={password} onChange={(e) => setPassword(e.target.value)} required /></label>
          <button className="primary" disabled={busy}>{busy ? "Signing in…" : "Sign in"}</button>
        </>
      ) : (
        <p className="login-note">Sign-in is not set up yet. In <code>backend/</code> run <code>uv run bsemc admin-user &lt;name&gt;</code>, then restart the API.</p>
      )}
      {msg && <p className="login-err" role="alert">{msg}</p>}
    </form>
  );
}

export default function LoginPage() {
  return <div className="login"><Suspense><LoginForm /></Suspense></div>;
}
