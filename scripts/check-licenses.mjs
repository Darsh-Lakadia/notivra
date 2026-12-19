// Fails when a JavaScript dependency has a license outside the allowlist of ADR-0014.
// Usage: pnpm licenses list --json | node scripts/check-licenses.mjs
import { text } from "node:stream/consumers";

const ALLOWED = new Set([
  "0BSD",
  "Apache-2.0",
  "BlueOak-1.0.0",
  "BSD-2-Clause",
  "BSD-3-Clause",
  "CC0-1.0",
  "ISC",
  "MIT",
  "MIT-0",
  "MPL-2.0",
  "Python-2.0",
  "Unlicense",
]);

// Reviewed by hand. Each entry needs a reason.
const EXCEPTIONS = new Map([
  ["caniuse-lite", "CC-BY-4.0 covers browser data, used only while building"],
]);

/** "(MIT OR GPL-3.0)" is fine when one option is allowed; "MIT AND X" needs both. */
function isAllowed(expression) {
  const bare = expression.replace(/[()]/g, "");
  return bare
    .split(" OR ")
    .some((option) => option.split(" AND ").every((license) => ALLOWED.has(license.trim())));
}

const byLicense = JSON.parse(await text(process.stdin));
const violations = Object.entries(byLicense)
  .filter(([license]) => !isAllowed(license))
  .flatMap(([license, packages]) => packages.map(({ name }) => ({ name, license })))
  .filter(({ name }) => !EXCEPTIONS.has(name));

if (violations.length > 0) {
  console.error("Licenses that are not allowed (see docs/adr/0014):");
  for (const { name, license } of violations) console.error(`  ${name}: ${license}`);
  process.exit(1);
}
console.log("All dependency licenses are allowed.");
