import path from "node:path";
import { fileURLToPath } from "node:url";
import { defineConfig } from "vite";
import react from "@vitejs/plugin-react";
import { tanstackStart } from "@tanstack/react-start/plugin/vite";
import tailwindcss from "@tailwindcss/vite";
import { cloudflare } from "@cloudflare/vite-plugin";

const __filename = fileURLToPath(import.meta.url);
const __dirname = path.dirname(__filename);

export default defineConfig(({ command }) => ({
  resolve: {
    tsconfigPaths: true,
    alias: {
      "@": path.resolve(__dirname, "./src"),
    },
  },
  build: {
    chunkSizeWarningLimit: 2000,
    rollupOptions: {
      output: {
        manualChunks(id) {
          if (id.includes("node_modules")) {
            if (id.includes("lucide-react")) return "vendor-icons";
            if (id.includes("recharts")) return "vendor-charts";
            if (id.includes("framer-motion")) return "vendor-animation";
            if (id.includes("firebase")) return "vendor-firebase";
            if (id.includes("leaflet")) return "vendor-leaflet";
            if (id.includes("@tanstack")) return "vendor-tanstack";
          }
        },
      },
    },
  },
  ssr: {
    noExternal: ["firebase", "@firebase/app", "@firebase/auth"],
  },
  optimizeDeps: {
    include: [
      "react",
      "react-dom",
      "@tanstack/react-router",
      "@tanstack/react-query",
      "lucide-react",
      "axios",
      "framer-motion",
      "firebase/app",
      "firebase/auth",
      "date-fns",
      "sonner",
    ],
  },
  server: {
    allowedHosts: true,
    watch: {
      ignored: ["**/node_modules/**", "**/.git/**", "**/dist/**", "**/.wrangler/**"],
    },
    proxy: {
      "/api": {
        target: process.env.VITE_API_URL || "http://127.0.0.1:8001",
        changeOrigin: true,
        secure: false,
        ws: true,
        configure: (proxy) => {
          proxy.on("error", (err: NodeJS.ErrnoException, _req, res) => {
            if (err?.code === "ECONNRESET" || err?.code === "ECONNABORTED") {
              if (res && "headersSent" in res && !res.headersSent && "writeHead" in res) {
                res.writeHead(499).end();
              }
              return;
            }
          });
        },
      },
    },
    headers: {
      // Remove COOP restriction so Google Sign-In popup can call window.close/closed on opener
      "Cross-Origin-Opener-Policy": "unsafe-none",
      "Cross-Origin-Embedder-Policy": "unsafe-none",
    },
  },
  plugins: [
    tanstackStart({
      server: { entry: "src/server.ts" },
    }),
    tailwindcss(),
    react(),
    ...(command === "build"
      ? [
          cloudflare({
            viteEnvironment: {
              name: "ssr",
            },
          }),
        ]
      : []),
  ],
}));