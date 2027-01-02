"use client";

import { zodResolver } from "@hookform/resolvers/zod";
import { useMutation } from "@tanstack/react-query";
import Link from "next/link";
import { useForm } from "react-hook-form";

import { SubmitButton } from "@/components/shared/submit-button";
import { TextField } from "@/components/shared/text-field";
import { FieldError, FieldGroup } from "@/components/ui/field";
import { forgotPasswordMutation } from "@/lib/api/generated/@tanstack/react-query.gen";
import { showError } from "@/lib/form-errors";

import { emailSchema } from "../schemas";

import { AuthHeading } from "./auth-heading";

export function ForgotPasswordForm() {
  const form = useForm({ resolver: zodResolver(emailSchema), defaultValues: { email: "" } });
  const request = useMutation({
    ...forgotPasswordMutation(),
    onError: (error) => showError(form, error),
  });
  const { errors } = form.formState;

  if (request.isSuccess) {
    return (
      <AuthHeading title="Check your inbox">
        If <strong className="text-foreground">{request.variables.body.email}</strong> has an
        account, a link to choose a new password is on its way. It works for 1 hour.
      </AuthHeading>
    );
  }
  return (
    <>
      <AuthHeading title="Reset your password">
        Enter your email address and we send you a link. Or{" "}
        <Link href="/login" className="underline underline-offset-4 hover:text-foreground">
          log in
        </Link>
        .
      </AuthHeading>
      <form
        method="post"
        noValidate
        onSubmit={form.handleSubmit((body) => request.mutate({ body }))}
      >
        <FieldGroup>
          <TextField
            label="Email"
            type="email"
            autoComplete="username"
            error={errors.email?.message}
            {...form.register("email")}
          />
          <FieldError>{errors.root?.message}</FieldError>
          <SubmitButton pending={request.isPending}>Send link</SubmitButton>
        </FieldGroup>
      </form>
    </>
  );
}
