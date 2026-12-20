import { readdirSync } from "node:fs";

import { defineConfig, globalIgnores } from "eslint/config";
import nextVitals from "eslint-config-next/core-web-vitals";
import nextTypescript from "eslint-config-next/typescript";
import prettier from "eslint-config-prettier/flat";

const features = readdirSync(new URL("./src/features", import.meta.url), { withFileTypes: true })
  .filter((entry) => entry.isDirectory())
  .map((entry) => entry.name);
// server.ts is separate, because client components must not import server-only code.
const publicApis = features.flatMap((feature) => [
  `./${feature}/index.ts`,
  `./${feature}/server.ts`,
]);

// The dependency direction from ADR-0003: app -> features -> components -> hooks, lib.
const boundaries = [
  { target: "./src/features", from: "./src/app" },
  { target: "./src/components", from: ["./src/app", "./src/features"] },
  { target: "./src/hooks", from: ["./src/app", "./src/features", "./src/components"] },
  { target: "./src/lib", from: ["./src/app", "./src/features", "./src/components", "./src/hooks"] },
  {
    target: "./src/app",
    from: "./src/features",
    except: publicApis,
    message: "Import a feature through its index.ts or server.ts.",
  },
  ...features.map((feature) => ({
    target: `./src/features/${feature}`,
    from: "./src/features",
    except: [`./${feature}`, ...publicApis],
    message: "Import another feature through its index.ts or server.ts.",
  })),
];

// The preset tries Node's resolution first, which knows neither "@/" nor TypeScript. Asking only
// the TypeScript resolver gives the same answers in a fraction of the time.
const next = nextVitals.map((config) => {
  const resolvers = Object.entries(config.settings?.["import/resolver"] ?? {});
  if (resolvers.length === 0) return config;
  const typescript = resolvers.filter(([name]) => name.includes("resolver-typescript"));
  const settings = { ...config.settings, "import/resolver": Object.fromEntries(typescript) };
  return { ...config, settings };
});

export default defineConfig(
  globalIgnores([
    ".next/**",
    "next-env.d.ts",
    "src/lib/api/generated/**",
    "playwright-report/**",
    "test-results/**",
  ]),
  next,
  nextTypescript,
  {
    files: ["**/*.{ts,tsx}"],
    languageOptions: {
      parserOptions: { projectService: true, tsconfigRootDir: import.meta.dirname },
    },
    rules: {
      "@typescript-eslint/consistent-type-imports": "error",
      "@typescript-eslint/no-floating-promises": "error",
      "@typescript-eslint/no-misused-promises": [
        "error",
        // React event handlers may be async.
        { checksVoidReturn: { attributes: false } },
      ],
      "@typescript-eslint/switch-exhaustiveness-check": "error",
    },
  },
  {
    // Files do not move during a run, so nothing has to be looked up twice.
    settings: { "import/cache": { lifetime: Infinity } },
    rules: {
      // Following packages as well takes minutes, and they cannot import this app.
      "import/no-cycle": ["error", { ignoreExternal: true }],
      "import/no-restricted-paths": ["error", { zones: boundaries }],
      "import/order": [
        "error",
        {
          alphabetize: { order: "asc" },
          groups: ["builtin", "external", "internal", "parent", "sibling", "index"],
          "newlines-between": "always",
          pathGroups: [{ pattern: "@/**", group: "internal" }],
        },
      ],
      "no-console": ["error", { allow: ["error"] }],
    },
  },
  prettier,
);
