import { defineConfig } from "vite";
import react from "@vitejs/plugin-react";

// The build lands inside the Python package, where FastAPI serves it.
export default defineConfig({
  plugins: [react()],
  build: { outDir: "../talent_match/web/static", emptyOutDir: true },
  server: { proxy: { "/api": "http://127.0.0.1:8000" } },
});
