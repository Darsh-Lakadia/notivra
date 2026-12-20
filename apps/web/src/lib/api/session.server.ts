import "server-only";

import { cookies } from "next/headers";

/** Options for the generated client that make a request as the visitor of the current page. */
export async function asVisitor() {
  return { headers: { cookie: (await cookies()).toString() }, cache: "no-store" } as const;
}
