import { defineConfig } from "vite";
import react from "@vitejs/plugin-react";
import tailwindcss from "@tailwindcss/vite";
import path from "node:path";

// 本地预览：/api 只读代理到线上（仅 GET 使用）
export default defineConfig({
  base: "/app/",
  plugins: [react(), tailwindcss()],
  resolve: { alias: { "@": path.resolve(__dirname, "./src"), "next/image": path.resolve(__dirname, "./src/next-shims/image.tsx") } },
  server: { port: 5199, proxy: { "/api": { target: "https://voc.clysmart.cn", changeOrigin: true, secure: true } } },
  preview: { port: 5199, proxy: { "/api": { target: "https://voc.clysmart.cn", changeOrigin: true, secure: true } } },
  build: { outDir: "dist", chunkSizeWarningLimit: 2000 },
});
