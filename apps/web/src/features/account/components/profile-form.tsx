"use client";

import { zodResolver } from "@hookform/resolvers/zod";
import { useForm } from "react-hook-form";
import { toast } from "sonner";
import { z } from "zod";

import { PersonAvatar } from "@/components/shared/person-avatar";
import { SubmitButton } from "@/components/shared/submit-button";
import { TextField } from "@/components/shared/text-field";
import { displayNameSchema, useCurrentUser } from "@/features/auth";
import { showError } from "@/lib/form-errors";

import { useUpdateProfile } from "../hooks/use-update-profile";

const profileSchema = z.object({ display_name: displayNameSchema });

export function ProfileForm() {
  const user = useCurrentUser();
  const form = useForm({
    resolver: zodResolver(profileSchema),
    values: { display_name: user.display_name },
  });
  const update = useUpdateProfile();
  const { errors, isDirty } = form.formState;

  return (
    <form
      noValidate
      className="flex items-start gap-4"
      onSubmit={form.handleSubmit((body) =>
        update.mutate(
          { body },
          {
            onSuccess: () => toast.success("Name saved"),
            onError: (error) => showError(form, error),
          },
        ),
      )}
    >
      <PersonAvatar person={user} className="mt-1 size-14 text-xl" />
      <div className="max-w-64 flex-1">
        <TextField
          label="Name"
          autoComplete="name"
          error={errors.display_name?.message ?? errors.root?.message}
          {...form.register("display_name")}
        />
      </div>
      {isDirty && (
        <SubmitButton pending={update.isPending} className="mt-7 w-auto px-3">
          Save
        </SubmitButton>
      )}
    </form>
  );
}
