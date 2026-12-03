"use client";
import { useRouter } from "next/navigation";
import type { KeyboardEvent, MouseEvent } from "react";

const INTERACTIVE = "a,button,input,select,textarea,label,[role=switch],[role=radio]";

/** Props that make a whole box or table row open `href`. Clicks on links, buttons and inputs inside
 * still do their own thing; Cmd/Ctrl-click and external URLs open a new tab; Enter works too. */
export function useBoxLink() {
  const router = useRouter();
  return (href: string | null | undefined, opts: { external?: boolean; onOpen?: () => void } = {}) => {
    if (!href && !opts.onOpen) return {};
    const go = (newTab: boolean) => {
      if (opts.onOpen) return opts.onOpen();
      if (!href) return;
      if (opts.external || newTab) window.open(href, "_blank", "noopener,noreferrer");
      else router.push(href);
    };
    return {
      className: "box-link",
      role: "link",
      tabIndex: 0,
      onClick: (e: MouseEvent) => {
        if ((e.target as HTMLElement).closest(INTERACTIVE)) return;
        if (window.getSelection()?.toString()) return; // selecting text is not a click
        go(e.metaKey || e.ctrlKey);
      },
      onKeyDown: (e: KeyboardEvent) => {
        if (e.key === "Enter" && e.target === e.currentTarget) go(e.metaKey || e.ctrlKey);
      },
    };
  };
}
