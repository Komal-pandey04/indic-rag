// BACKEND_URL is where the FastAPI service runs. The browser always talks to same-origin /api/*, which Next proxies.
// For very large uploads in production (e.g. on Vercel) set NEXT_PUBLIC_API_URL to the backend's public URL instead
// and add the frontend origin to the backend's CORS_ORIGINS.
const backend = (process.env.BACKEND_URL || "http://127.0.0.1:8000").replace(/\/$/, "");

/** @type {import('next').NextConfig} */
const nextConfig = {
  reactStrictMode: true,
  poweredByHeader: false,
  async rewrites() {
    return [{ source: "/api/:path*", destination: `${backend}/api/:path*` }];
  },
  webpack(config) {
    config.resolve.alias.canvas = false; // pdf.js optional dependency
    return config;
  },
};

export default nextConfig;
