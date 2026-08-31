import tailwindcss from "@tailwindcss/vite";
import react from "@vitejs/plugin-react";
import { defineConfig } from "vite";

const cockpitPort = process.env.COCKPIT_PORT ?? process.env.HEIMDALL_PORT ?? "3847";
const webPort = Number(process.env.COCKPIT_WEB_PORT ?? "5173");

export default defineConfig({
  plugins: [react(), tailwindcss()],
  server: {
    host: "127.0.0.1",
    port: webPort,
    proxy: {
      "/api": {
        target: `http://127.0.0.1:${cockpitPort}`,
        ws: true,
      },
    },
  },
  preview: { host: "127.0.0.1", port: 4173 },
});
