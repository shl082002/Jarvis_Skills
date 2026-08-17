import tailwindcss from "@tailwindcss/vite";
import react from "@vitejs/plugin-react";
import { defineConfig } from "vite";

const cockpitPort = process.env.COCKPIT_PORT ?? process.env.HEIMDALL_PORT ?? "3847";

export default defineConfig({
  plugins: [react(), tailwindcss()],
  server: {
    host: "127.0.0.1",
    port: 5173,
    proxy: { "/api": `http://127.0.0.1:${cockpitPort}` },
  },
  preview: { host: "127.0.0.1", port: 4173 },
});
