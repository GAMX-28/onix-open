import { defineConfig } from "vite";
import react from "@vitejs/plugin-react";
import { viteSingleFile } from "vite-plugin-singlefile";
export default defineConfig({ plugins: [react(), viteSingleFile()], build: { outDir: "dist", assetsInlineLimit: 100000000 },
  server: { proxy: { "/api": "http://127.0.0.1:8790", "/app": "http://127.0.0.1:8790", "/panel": "http://127.0.0.1:8790" } } });
