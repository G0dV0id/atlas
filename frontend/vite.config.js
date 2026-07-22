import { defineConfig } from "vite";
import react from "@vitejs/plugin-react";
import path from "path";

// https://vite.dev/config/
export default defineConfig({
  plugins: [react()],
  resolve: {
    alias: {
      // Lets every component import via "@/components/ui/button" etc.
      // instead of fragile relative paths like "../../components/ui/button"
      // that break every time a file moves. This matches the shadcn/ui
      // convention exactly, which is why every shadcn component file in
      // this project imports from "@/lib/utils" rather than a relative path.
      "@": path.resolve(__dirname, "./src"),
    },
  },
  server: {
    // Listen on all interfaces so the Vite dev server is reachable from
    // outside the Docker container (0.0.0.0), not just localhost inside
    // it — otherwise `docker compose up` would start a dev server you
    // can't actually reach from your host machine's browser.
    host: "0.0.0.0",
    port: 5173,
  },
});
