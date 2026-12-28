import react from "@vitejs/plugin-react";
import {defineConfig} from "vite";

// npm run dev: the page reloads at each change and talks to a running Python server
const server = process.env.SIMULATOR || "http://localhost:8001";

export default defineConfig({
  plugins: [react()],
  server: {proxy: {"/api": server, "/ws": {target: server, ws: true}}},
  build: {chunkSizeWarningLimit: 1500},      // deck.gl alone weighs about 1 MB
  test: {include: ["tests/**/*.test.js"]},
});
