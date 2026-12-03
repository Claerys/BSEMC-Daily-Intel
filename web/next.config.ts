import type { NextConfig } from "next";

// The browser calls /api on this origin and Next forwards it to FastAPI, so the session cookie is
// first-party. BSEMC_API_INTERNAL is where the API listens (default: the compose port on this machine).
const API = process.env.BSEMC_API_INTERNAL ?? "http://localhost:8010";

const config: NextConfig = {
  reactStrictMode: true,
  devIndicators: false, // the dev badge sat on top of the rail
  async rewrites() {
    return [{ source: "/api/:path*", destination: `${API}/api/:path*` }];
  },
};
export default config;
