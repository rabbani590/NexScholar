import { fileURLToPath } from "node:url";
import react from "@vitejs/plugin-react";
import { defineConfig } from "vitest/config";

export default defineConfig({
  plugins: [react()],
  resolve: { alias: { "@": fileURLToPath(new URL(".", import.meta.url)) } },
  // Tests in .tsx files render components and ask for a browser-like page in their first line.
  test: { include: ["**/*.test.{ts,tsx}"], exclude: ["node_modules/**", ".next/**"], setupFiles: ["test/setup.ts"] },
});
