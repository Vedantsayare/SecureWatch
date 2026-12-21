import path from "node:path";

import tailwindcss from "@tailwindcss/vite";
import react from "@vitejs/plugin-react";
import { defineConfig } from "vite";

const root = import.meta.dirname;

export default defineConfig({
  plugins: [react(), tailwindcss()],
  // In the container node_modules belongs to root, so the cache lives elsewhere.
  cacheDir: process.env.VITE_CACHE_DIR ?? "node_modules/.vite",
  resolve: {
    alias: {
      "@": path.resolve(root, "src"),
      // The original injects a <style> element, which our Content-Security-Policy forbids.
      "react-remove-scroll": path.resolve(root, "src/lib/removeScroll.tsx"),
    },
  },
  server: {
    host: true,
    port: 5173,
    strictPort: true,
    watch: { usePolling: true, interval: 400 },
    proxy: { "/api": { target: process.env.API_PROXY_TARGET ?? "http://localhost:8000" } },
  },
  build: {
    // Inlined assets become data: URLs, which the policy does not allow either.
    assetsInlineLimit: 0,
    rollupOptions: { output: { manualChunks: { charts: ["recharts"] } } },
  },
});
