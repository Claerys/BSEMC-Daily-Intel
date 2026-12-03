"use client";
import { usePathname } from "next/navigation";
import { useEffect, useRef, useState, type FormEvent } from "react";

// One shared login, so each person's display name lives in their browser. It signs approvals,
// labels and delivery-mode changes. Asked once; shown and editable in the header.
const KEY = "bsemc-name";
const CHANGED = "bsemc-name-changed";
const ASK = "bsemc-ask-name";

function read(): string {
  try { return localStorage.getItem(KEY) ?? ""; } catch { return ""; }
}

export function useWho(): string {
  const [who, setWho] = useState("");
  useEffect(() => {
    setWho(read());
    const f = () => setWho(read());
    window.addEventListener(CHANGED, f);
    return () => window.removeEventListener(CHANGED, f);
  }, []);
  return who;
}

/** Opens the name dialog. Call it when an action needs a name and none is set. */
export function askWho(reason?: string) {
  window.dispatchEvent(new CustomEvent(ASK, { detail: reason }));
}

export function WhoChip() {
  const who = useWho();
  const path = usePathname();
  const ref = useRef<HTMLDialogElement>(null);
  const [draft, setDraft] = useState("");
  const [reason, setReason] = useState("");
  const open = (why = "") => { setDraft(read()); setReason(why); ref.current?.showModal(); };
  useEffect(() => {
    const f = (e: Event) => open((e as CustomEvent<string | undefined>).detail ?? "");
    window.addEventListener(ASK, f);
    return () => window.removeEventListener(ASK, f);
  }, []);
  useEffect(() => { if (path !== "/login" && !read()) open("Before you start: which name should sign your approvals and labels?"); }, [path]);
  const save = (e: FormEvent) => {
    e.preventDefault();
    const v = draft.trim();
    if (!v) return;
    try { localStorage.setItem(KEY, v); } catch { /* storage unavailable */ }
    window.dispatchEvent(new Event(CHANGED));
    ref.current?.close();
  };
  return (
    <>
      <button className={`who-chip ${who ? "" : "unset"}`} onClick={() => open()} title="Your name, used to sign approvals and labels">
        <span className="dot" aria-hidden>{who ? who.slice(0, 1).toUpperCase() : "?"}</span>
        <span className="nm">{who || "Set your name"}</span>
      </button>
      <dialog ref={ref} className="name-dialog" onClick={(e) => { if (e.target === ref.current) ref.current?.close(); }}>
        <form onSubmit={save}>
          <h2>Your name</h2>
          <p className="muted">{reason || "Shown on approvals, labels and delivery changes, so the club can see who signed off what."} It is stored in this browser only.</p>
          <input autoFocus value={draft} onChange={(e) => setDraft(e.target.value)} placeholder="e.g. Alex" maxLength={60} />
          <div className="row" style={{ justifyContent: "flex-end" }}>
            <button type="button" className="ghost" onClick={() => ref.current?.close()}>Later</button>
            <button className="primary" disabled={!draft.trim()}>Save</button>
          </div>
        </form>
      </dialog>
    </>
  );
}
