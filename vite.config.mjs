import path from "node:path";
import { fileURLToPath } from "node:url";

import { defineConfig } from "vite";
import react from "@vitejs/plugin-react";

const rootDir = path.dirname(fileURLToPath(import.meta.url));
const frontendDir = path.resolve(rootDir, "frontend");

export default defineConfig({
  root: frontendDir,
  plugins: [react()],
  server: {
    port: 5173,
    fs: {
      allow: [rootDir]
    }
  },
  build: {
    outDir: path.resolve(frontendDir, "dist"),
    emptyOutDir: true,
    assetsDir: "bundle"
  }
});
