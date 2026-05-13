import { defineConfig } from "vite";
import react from "@vitejs/plugin-react";

// In Docker, the browser hits Vite on localhost but the proxy runs in Node and must
// reach the backend by Compose service name, not localhost.
const devBackendOrigin =
  process.env.VITE_DEV_BACKEND_ORIGIN ?? "http://127.0.0.1:8000";
const devBackendWs = devBackendOrigin.replace(/^http/, "ws");

export default defineConfig({
  plugins: [react()],
  server: {
    host: "0.0.0.0",
    port: 3000,
    proxy: {
      "/api": {
        target: devBackendOrigin,
        changeOrigin: true,
      },
      "/ws": {
        target: devBackendWs,
        ws: true,
      },
    },
  },
});
