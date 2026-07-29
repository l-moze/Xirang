import { defineConfig } from "vite";
import react from "@vitejs/plugin-react";

// 开发态把 API 代理到本地控制面；生产构建与后端同源部署（相对路径请求）。
export default defineConfig({
  plugins: [react()],
  server: {
    port: 5173,
    strictPort: true,
    proxy: {
      "/tasks": {
        target: process.env.XIRANG_API_TARGET ?? "http://127.0.0.1:8787",
        changeOrigin: true,
        // React Router 的文档级回退必须由 SPA 接管；fetch/SSE 不发送 text/html。
        bypass: (request) =>
          request.headers.accept?.includes("text/html") ? "/index.html" : undefined,
      },
      "/health": {
        target: process.env.XIRANG_API_TARGET ?? "http://127.0.0.1:8787",
        changeOrigin: true,
      },
    },
  },
  build: {
    target: "es2022",
    sourcemap: true,
  },
  worker: {
    format: "es",
  },
});
