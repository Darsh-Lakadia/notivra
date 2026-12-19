import type { Metadata } from "next";
import { redirect } from "next/navigation";

import { RegisterForm } from "@/features/auth";
import { getUser } from "@/features/auth/server";

export const metadata: Metadata = { title: "Create your account" };

export default async function RegisterPage() {
  if (await getUser()) redirect("/home");
  return <RegisterForm />;
}
