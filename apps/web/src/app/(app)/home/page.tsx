import { redirect } from "next/navigation";

import { requireUser } from "@/features/auth/server";
import { getWorkspaces } from "@/features/workspaces/server";

/** Opens the workspace that was used last. */
export default async function HomePage() {
  await requireUser();
  const [latest] = (await getWorkspaces()).data;
  // Everyone has a personal workspace that cannot be deleted.
  if (!latest) throw new Error("This account has no workspace.");
  redirect(`/w/${latest.id}`);
}
