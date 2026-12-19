import { defineConfig } from "@hey-api/openapi-ts";

export default defineConfig({
  // Written by `uv run python -m scripts.export_openapi` in apps/api.
  input: "../api/openapi.json",
  output: "src/lib/api/generated",
  plugins: [
    "@hey-api/typescript",
    { name: "@hey-api/sdk" },
    { name: "@hey-api/client-next", runtimeConfigPath: "./src/lib/api/client-config" },
    "zod",
    "@tanstack/react-query",
  ],
});
