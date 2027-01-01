"use client";

import { zodResolver } from "@hookform/resolvers/zod";
import { useMutation, useQueryClient } from "@tanstack/react-query";
import type { Route } from "next";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { useForm } from "react-hook-form";

import { SubmitButton } from "@/components/shared/submit-button";
import { TextField } from "@/components/shared/text-field";
import { FieldError, FieldGroup } from "@/components/ui/field";
import { loginMutation } from "@/lib/api/generated/@tanstack/react-query.gen";
import { getProblem } from "@/lib/api/problem";
import { showError } from "@/lib/form-errors";

import { loginSchema } from "../schemas";

import { AuthHeading } from "./auth-heading";
import { PasswordField } from "./password-field";
import { ResendButton } from "./resend-button";

export function LoginForm({ next }: { next: Route }) {
  const router = useRouter();
  const queryClient = useQueryClient();
  const form = useForm({
    resolver: zodResolver(loginSchema),
    defaultValues: { email: "", password: "" },
  });
  const logIn = useMutation({
    ...loginMutation(),
    onSuccess: () => {
      // Nothing cached before the login may be shown to this user.
      queryClient.clear();
      router.replace(next);
      router.refresh();
    },
    onError: (error) => showError(form, error),
  });
  const { errors } = form.formState;

  if (getProblem(logIn.error)?.code === "email_not_verified" && logIn.variables) {
    const { email } = logIn.variables.body;
    return (
      <>
        <AuthHeading title="Verify your email address first">
          Open the link we sent to <strong className="text-foreground">{email}</strong>, then log in
          again.
        </AuthHeading>
        <ResendButton email={email} />
      </>
    );
  }

  return (
    <>
      <AuthHeading title="Log in">
        New here?{" "}
        <Link href="/register" className="underline underline-offset-4 hover:text-foreground">
          Create an account
        </Link>
      </AuthHeading>
      <form method="post" noValidate onSubmit={form.handleSubmit((body) => logIn.mutate({ body }))}>
        <FieldGroup>
          <TextField
            label="Email"
            type="email"
            autoComplete="username"
            error={errors.email?.message}
            {...form.register("email")}
          />
          <PasswordField
            autoComplete="current-password"
            error={errors.password?.message}
            {...form.register("password")}
          />
          <FieldError>{errors.root?.message}</FieldError>
          <Link
            href="/forgot-password"
            className="-mt-2 w-fit text-sm text-muted-foreground underline underline-offset-4 hover:text-foreground"
          >
            Forgot password?
          </Link>
          <SubmitButton pending={logIn.isPending || logIn.isSuccess}>Log in</SubmitButton>
        </FieldGroup>
      </form>
    </>
  );
}
