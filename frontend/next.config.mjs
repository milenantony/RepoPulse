const backend = (process.env.REPOPULSE_BACKEND_URL || "http://127.0.0.1:8000").replace(/\/$/, "");

export default {
  devIndicators: false,
  skipTrailingSlashRedirect: true,
  async rewrites() {
    return [
      { source: "/analyze/:path*", destination: `${backend}/analyze/` },
      { source: "/sign-in/:path*", destination: `${backend}/sign-in/` },
      { source: "/register/:path*", destination: `${backend}/register/` },
      { source: "/sign-out/:path*", destination: `${backend}/sign-out/` },
      { source: "/api/:path*/", destination: `${backend}/api/:path*/` },
      { source: "/static/:path*", destination: `${backend}/static/:path*` },
    ];
  },
};
