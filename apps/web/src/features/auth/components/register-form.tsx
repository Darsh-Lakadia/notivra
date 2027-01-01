"use client";

import { zodResolver } from "@hookform/resolvers/zod";
import { useMutation } from "@tanstack/react-query";
import Link from "next/link";
import { useForm } from "react-hook-form";

import { SubmitButton } from "@/components/shared/submit-button";
import { TextField } from "@/components/shared/text-field";
import { FieldError, FieldGroup } from "@/components/ui/field";
import { registerMutation } from "@/lib/api/generated/@tanstack/react-query.gen";
import { showError } from "@/lib/form-errors";

import { registerSchema } from "../schemas";

import { AuthHeading } from "./auth-heading";
import { PasswordField } from "./password-field";
import { ResendButton } from "./resend-button";

export function RegisterForm() {
  const form = useForm({
    resolver: zodResolver(registerSchema),
    defaultValues: { display_name: "", email: "", password: "" },
  });
  const signUp = useMutation({
    ...registerMutation(),
    onError: (error) => showError(form, error),
  });
  const { errors } = form.formState;

  if (signUp.isSuccess) {
    const { email } = signUp.variables.body;
    return (
      <>
        <AuthHeading title="Check your inbox">
          We sent an email to <strong className="text-foreground">{email}</strong>. Open the link in
          it to continue.
        </AuthHeading>
        <ResendButton email={email} />
      </>
    );
  }

  return (
    <>
      <AuthHeading title="Create your account">
        Already have one?{" "}
        <Link href="/login" className="underline underline-offset-4 hover:text-foreground">
          Log in
        </Link>
      </AuthHeading>
      <form
        method="post"
        noValidate
        onSubmit={form.handleSubmit((body) => signUp.mutate({ body }))}
      >
        <FieldGroup>
          <TextField
            label="Name"
            autoComplete="name"
            error={errors.display_name?.message}
            {...form.register("display_name")}
          />
          <TextField
            label="Email"
            type="email"
            autoComplete="email"
            error={errors.email?.message}
            {...form.register("email")}
          />
          <PasswordField
            autoComplete="new-password"
            description="At least 12 characters. A few unrelated words work well."
            error={errors.password?.message}
            {...form.register("password")}
          />
          <FieldError>{errors.root?.message}</FieldError>
          <SubmitButton pending={signUp.isPending}>Create account</SubmitButton>
        </FieldGroup>
      </form>
    </>
  );
}
