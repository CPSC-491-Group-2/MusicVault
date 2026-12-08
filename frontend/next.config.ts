import type { NextConfig } from "next";

const nextConfig: NextConfig = {
  output: "standalone",
  // The app is served from 127.0.0.1 (Spotify rejects localhost redirect URIs),
  // so the dev server must accept that origin or the client JS never loads.
  allowedDevOrigins: ["127.0.0.1"],
  images: {
    remotePatterns: [
      {
        protocol: "https",
        hostname: "i.scdn.co",
        port: "",
        pathname: "/image/**",
        search: "",
      },
      {
        protocol: "https",
        hostname: "cdn-images.dzcdn.net",
        port: "",
        pathname: "/**",
        search: "",
      },
      {
        protocol: "https",
        hostname: "e-cdns-images.dzcdn.net",
        port: "",
        pathname: "/**",
        search: "",
      },
    ],
  },
  // Proxies API calls to Flask; resolved at build time.
  async rewrites() {
    return [
      {
        source: "/api/:path*",
        destination: `${process.env.BACKEND_URL ?? "http://127.0.0.1:5000"}/api/:path*`,
      },
    ];
  },
};

export default nextConfig;
