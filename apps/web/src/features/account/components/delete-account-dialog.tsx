"use client";

import { zodResolver } from "@hookform/resolvers/zod";
import { useMutation } from "@tanstack/react-query";
import { useForm } from "react-hook-form";

import { SubmitButton } from "@/components/shared/submit-button";
import { Button } from "@/components/ui/button";
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogHeader,
  DialogTitle,
  DialogTrigger,
} from "@/components/ui/dialog";
import { FieldError, FieldGroup } from "@/components/ui/field";
import { PasswordField, passwordSchema } from "@/features/auth";
import { deleteAccountMutation } from "@/lib/api/generated/@tanstack/react-query.gen";
import { showError } from "@/lib/form-errors";

export function DeleteAccountDialog() {
  return (
    <Dialog>
      <DialogTrigger asChild>
        <Button variant="destructive">Delete account</Button>
      </DialogTrigger>
      <DialogContent>
        <DialogHeader>
          <DialogTitle>Delete your account?</DialogTitle>
          <DialogDescription>
            Your account, your personal workspace and everything in it are deleted for good. This
            cannot be undone.
          </DialogDescription>
        </DialogHeader>
        <DeleteAccountForm />
      </DialogContent>
    </Dialog>
  );
}

function DeleteAccountForm() {
  const form = useForm({
    resolver: zodResolver(passwordSchema),
    defaultValues: { password: "" },
  });
  const remove = useMutation({
    ...deleteAccountMutation(),
    // A full page load, so that nothing of this user's data stays in memory.
    onSuccess: () => window.location.replace("/"),
    onError: (error) => showError(form, error),
  });
  const { errors } = form.formState;

  return (
    <form method="post" noValidate onSubmit={form.handleSubmit((body) => remove.mutate({ body }))}>
      <FieldGroup>
        <PasswordField
          autoComplete="current-password"
          error={errors.password?.message}
          {...form.register("password")}
        />
        <FieldError>{errors.root?.message}</FieldError>
        <SubmitButton variant="destructive" pending={remove.isPending || remove.isSuccess}>
          Delete account
        </SubmitButton>
      </FieldGroup>
    </form>
  );
}
