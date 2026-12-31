import react from "@vitejs/plugin-react";
import {defineConfig} from "vite";

// npm run dev: the page reloads at each change and talks to the running control centre
const server = process.env.CONTROL || "http://localhost:8002";

export default defineConfig({
  plugins: [react()],
  server: {proxy: {"/api": server, "/drift": server}},
  test: {include: ["tests/**/*.test.js"]},
});
