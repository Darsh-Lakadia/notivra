import "server-only";

import { cookies } from "next/headers";
import { redirect } from "next/navigation";
import { cache } from "react";

import { getCurrentUser } from "@/lib/api/generated/sdk.gen";
import type { CurrentUser } from "@/lib/api/generated/types.gen";

/** The signed-in user, or null. Asks the API once per page, however many components call it. */
export const getUser = cache(async (): Promise<CurrentUser | null> => {
  const cookieStore = await cookies();
  if (!cookieStore.has("sid")) return null;
  const { data, error, response } = await getCurrentUser({
    headers: { cookie: cookieStore.toString() },
    cache: "no-store",
  });
  if (data) return data;
  if (response?.status === 401) return null;
  throw new Error("The current user could not be loaded.", { cause: error });
});

/** For pages that need a signed-in user. The proxy only checks that a cookie exists. */
export async function requireUser(): Promise<CurrentUser> {
  return (await getUser()) ?? redirect("/login");
}
