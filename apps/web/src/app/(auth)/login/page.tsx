import type { Metadata } from "next";
import { redirect } from "next/navigation";

import { LoginForm, safeNext } from "@/features/auth";
import { getUser } from "@/features/auth/server";

export const metadata: Metadata = { title: "Log in" };

export default async function LoginPage({ searchParams }: PageProps<"/login">) {
  const next = safeNext((await searchParams).next);
  if (await getUser()) redirect(next);
  return <LoginForm next={next} />;
}
