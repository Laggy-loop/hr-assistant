import { defineConfig } from "vite";
import react from "@vitejs/plugin-react";
import tailwindcss from "@tailwindcss/vite";

export default defineConfig({
  plugins: [react(), tailwindcss()],
  server: {
    // Reachable from the host browser and from the docker-compose network.
    host: true,
    port: 5173,
    // Host-side dev server proxies API/dev calls to the compose backend
    // (same-origin from the browser's perspective -> no CORS).
    proxy: {
      "/api": "http://localhost:8000",
      "/dev": "http://localhost:8000",
      "/health": "http://localhost:8000",
    },
  },
});
