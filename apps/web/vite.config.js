import { defineConfig } from "vite";
export default defineConfig({
  build: {
    rolldownOptions: {
      input: {
        app: "index.html",
        site: "tanitim/index.html",
        guide: "rehber/index.html",
      },
    },
  },
  server: { proxy: { "/api": "http://127.0.0.1:3000" } },
});
