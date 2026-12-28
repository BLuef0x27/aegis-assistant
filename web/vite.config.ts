import { defineConfig } from "vite";
import react from "@vitejs/plugin-react";

// The API base is read at build/runtime from VITE_API_BASE (default: local uvicorn).
export default defineConfig({
  plugins: [react()],
  server: { port: 5173 },
});
