import { defineConfig } from "vite";
export default defineConfig(({ mode }) => ({
  build: { assetsInlineLimit: mode === "demo" ? 100000 : 4096 },
  base: "./",
  publicDir: false,
  define: { __DEMO__: JSON.stringify(mode === "demo") },
}));
