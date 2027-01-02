"use client";

import { zodResolver } from "@hookform/resolvers/zod";
import { useMutation, useQueryClient } from "@tanstack/react-query";
import { useState } from "react";
import { useForm } from "react-hook-form";
import { toast } from "sonner";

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
import { changePasswordSchema, PasswordField } from "@/features/auth";
import {
  changePasswordMutation,
  listSessionsQueryKey,
} from "@/lib/api/generated/@tanstack/react-query.gen";
import { showError } from "@/lib/form-errors";

export function ChangePasswordDialog() {
  const [open, setOpen] = useState(false);

  return (
    <Dialog open={open} onOpenChange={setOpen}>
      <DialogTrigger asChild>
        <Button variant="outline">Change password</Button>
      </DialogTrigger>
      <DialogContent>
        <DialogHeader>
          <DialogTitle>Change password</DialogTitle>
          <DialogDescription>This logs you out on your other devices.</DialogDescription>
        </DialogHeader>
        <ChangePasswordForm onDone={() => setOpen(false)} />
      </DialogContent>
    </Dialog>
  );
}

function ChangePasswordForm({ onDone }: { onDone: () => void }) {
  const queryClient = useQueryClient();
  const form = useForm({
    resolver: zodResolver(changePasswordSchema),
    defaultValues: { current_password: "", new_password: "" },
  });
  const change = useMutation({
    ...changePasswordMutation(),
    onSuccess: () => {
      toast.success("Password changed");
      onDone();
      return queryClient.invalidateQueries({ queryKey: listSessionsQueryKey() });
    },
    onError: (error) => showError(form, error),
  });
  const { errors } = form.formState;

  return (
    <form method="post" noValidate onSubmit={form.handleSubmit((body) => change.mutate({ body }))}>
      <FieldGroup>
        <PasswordField
          label="Current password"
          autoComplete="current-password"
          error={errors.current_password?.message}
          {...form.register("current_password")}
        />
        <PasswordField
          label="New password"
          autoComplete="new-password"
          description="At least 12 characters."
          error={errors.new_password?.message}
          {...form.register("new_password")}
        />
        <FieldError>{errors.root?.message}</FieldError>
        <SubmitButton pending={change.isPending}>Change password</SubmitButton>
      </FieldGroup>
    </form>
  );
}
