import { getServerEnv } from "@/lib/env.server";

// Stop when the configuration is invalid. Next.js itself would log the error and keep running,
// with every request failing.
try {
  getServerEnv();
} catch (error) {
  console.error("Invalid configuration:", error);
  process.exit(1);
}
