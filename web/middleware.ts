import { NextResponse, type NextRequest } from "next/server";

// A cheap gate: no session cookie means the sign-in page. The API checks the cookie's signature on
// every request, so a forged cookie gets past this redirect but not past the data.
export function middleware(req: NextRequest) {
  if (req.cookies.has("bsemc_session")) return NextResponse.next();
  const url = req.nextUrl.clone();
  url.pathname = "/login";
  url.search = req.nextUrl.pathname === "/" ? "" : `?next=${encodeURIComponent(req.nextUrl.pathname)}`;
  return NextResponse.redirect(url);
}

export const config = { matcher: ["/((?!login|api|_next|icon.png|bsemc-logo.png|favicon.ico).*)"] };
