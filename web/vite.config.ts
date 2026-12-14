import { defineConfig } from "vite";
export default defineConfig(({ mode }) => {
  const demo = mode === "demo";
  if (
    !demo &&
    !["0", "false", "no", "off"].includes(
      (process.env.DEMO_MODE ?? "0").trim().toLowerCase(),
    )
  ) {
    throw Error("DEMO_MODE requires the dedicated demo build");
  }
  return {
    build: {
      modulePreload: { polyfill: !demo },
      assetsInlineLimit: demo ? 100000 : 4096,
    },
    base: "./",
    publicDir: false,
    envDir: false,
    define: { __DEMO__: JSON.stringify(demo) },
  };
});
