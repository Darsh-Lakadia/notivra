import type { Metadata } from "next";
import Link from "next/link";

import { Button } from "@/components/ui/button";
import { requireUser } from "@/features/auth/server";
import { ReceivedInvitations } from "@/features/workspaces";

export const metadata: Metadata = { title: "Invitations" };

export default async function InvitationsPage() {
  const user = await requireUser();

  return (
    <main className="mx-auto min-h-dvh max-w-xl px-6 pt-[12vh] pb-16">
      <h1 className="mb-6 text-2xl font-semibold tracking-tight">Invitations</h1>
      <ReceivedInvitations email={user.email} />
      <Button asChild variant="ghost" className="mt-6 -ml-2.5">
        <Link href="/home">Go to my workspace</Link>
      </Button>
    </main>
  );
}
