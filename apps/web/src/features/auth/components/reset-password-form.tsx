"use client";

import { zodResolver } from "@hookform/resolvers/zod";
import { useMutation } from "@tanstack/react-query";
import Link from "next/link";
import { useForm } from "react-hook-form";

import { SubmitButton } from "@/components/shared/submit-button";
import { Button } from "@/components/ui/button";
import { FieldError, FieldGroup } from "@/components/ui/field";
import { resetPasswordMutation } from "@/lib/api/generated/@tanstack/react-query.gen";
import { getProblem } from "@/lib/api/problem";
import { showError } from "@/lib/form-errors";

import { useTokenFromHash } from "../hooks/use-token-from-hash";
import { resetPasswordSchema } from "../schemas";

import { AuthHeading } from "./auth-heading";
import { PasswordField } from "./password-field";

export function ResetPasswordForm() {
  const token = useTokenFromHash();
  const form = useForm({
    resolver: zodResolver(resetPasswordSchema),
    defaultValues: { password: "" },
  });
  const reset = useMutation({
    ...resetPasswordMutation(),
    onError: (error) => showError(form, error),
  });
  const { errors } = form.formState;

  if (reset.isSuccess) {
    return (
      <>
        <AuthHeading title="Your password is changed">
          You were logged out on all devices. Log in with the new password.
        </AuthHeading>
        <Button asChild className="h-9 w-full">
          <Link href="/login">Log in</Link>
        </Button>
      </>
    );
  }
  if (token === "" || getProblem(reset.error)?.code === "invalid_token") {
    return (
      <>
        <AuthHeading title="This link no longer works">
          It has expired or was already used.
        </AuthHeading>
        <Button asChild className="h-9 w-full">
          <Link href="/forgot-password">Get a new link</Link>
        </Button>
      </>
    );
  }
  return (
    <>
      <AuthHeading title="Choose a new password" />
      <form
        method="post"
        noValidate
        onSubmit={form.handleSubmit(({ password }) =>
          reset.mutate({ body: { password, token: token ?? "" } }),
        )}
      >
        <FieldGroup>
          <PasswordField
            label="New password"
            autoComplete="new-password"
            description="At least 12 characters. A few unrelated words work well."
            error={errors.password?.message}
            {...form.register("password")}
          />
          <FieldError>{errors.root?.message}</FieldError>
          <SubmitButton pending={reset.isPending}>Change password</SubmitButton>
        </FieldGroup>
      </form>
    </>
  );
}
