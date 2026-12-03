import "./globals.css";
import { Geist, Geist_Mono, Newsreader } from "next/font/google";
import Link from "next/link";
import type { ReactNode } from "react";
import { InfoButton } from "@/lib/info";
import { Rail, SignOut, ThemeToggle } from "@/lib/ui";
import { WhoChip } from "@/lib/who";

// Self-hosted by Next at build time: no request to Google when the page loads, no blank first paint.
const ui = Geist({ subsets: ["latin"], variable: "--font-ui", display: "swap" });
const mono = Geist_Mono({ subsets: ["latin"], variable: "--font-mono", display: "swap" });
const serif = Newsreader({ subsets: ["latin"], axes: ["opsz"], style: ["normal", "italic"], variable: "--font-serif", display: "swap" });

export const metadata = { title: "BSEMC Research", description: "Bocconi Students Emerging Markets Club: research engine admin" };
export const viewport = { themeColor: "#070a08", width: "device-width", initialScale: 1 };

// Set the saved theme before first paint, so the page never flashes the wrong one.
const THEME = `try{var t=localStorage.getItem("bsemc-theme");if(t==="light"||t==="dark")document.documentElement.dataset.theme=t}catch(e){}`;

export default function RootLayout({ children }: { children: ReactNode }) {
  return (
    <html lang="en" data-theme="dark" className={`${ui.variable} ${mono.variable} ${serif.variable}`} suppressHydrationWarning>
      <head><script dangerouslySetInnerHTML={{ __html: THEME }} /></head>
      <body>
        <div className="chrome">
          <header className="header">
            <Link href="/" className="brand">
              <img src="/bsemc-logo.png" alt="BSEMC" width={36} height={36} />
              <span className="name"><b>BSEMC</b><span>Flagship ONE · research engine</span></span>
            </Link>
            <span className="env-pill">free sources · local AI model</span>
            <WhoChip />
            <InfoButton variant="header" />
            <ThemeToggle />
            <SignOut />
          </header>
        </div>
        <Rail />
        <div className="content"><main>{children}</main></div>
      </body>
    </html>
  );
}
