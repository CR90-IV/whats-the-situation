import { defineConfig } from "vite";
import { resolve } from "node:path";

// Relative base so the site works under a GitHub Pages project path (/<repo>/).
export default defineConfig({
  base: "./",
  build: {
    rollupOptions: {
      input: {
        index: resolve(__dirname, "index.html"),
        theme: resolve(__dirname, "theme.html"),
        log: resolve(__dirname, "log.html"),
        sources: resolve(__dirname, "sources.html"),
      },
    },
  },
});
