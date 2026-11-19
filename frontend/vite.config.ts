import { defineConfig } from "vite";
import react from "@vitejs/plugin-react";
import tailwindcss from "@tailwindcss/vite";

export default defineConfig({
  plugins: [react(), tailwindcss()],
  server: {
    // Reachable from the host browser and from the docker-compose network.
    host: true,
    port: 5173,
  },
});
