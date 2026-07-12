import { dirname, resolve } from "node:path";
import { fileURLToPath } from "node:url";

import react from "@vitejs/plugin-react";
import { build } from "vite";

const dashboardRoot = resolve(dirname(fileURLToPath(import.meta.url)), "..");

await build({
  root: dashboardRoot,
  envDir: dashboardRoot,
  plugins: [react()],
  build: {
    outDir: "dist"
  }
});

