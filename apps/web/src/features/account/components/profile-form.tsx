"use client";

import { zodResolver } from "@hookform/resolvers/zod";
import { useForm } from "react-hook-form";
import { toast } from "sonner";
import { z } from "zod";

import { PersonAvatar } from "@/components/shared/person-avatar";
import { SubmitButton } from "@/components/shared/submit-button";
import { TextField } from "@/components/shared/text-field";
import {
  DropdownMenu,
  DropdownMenuContent,
  DropdownMenuItem,
  DropdownMenuTrigger,
} from "@/components/ui/dropdown-menu";
import { displayNameSchema, useCurrentUser } from "@/features/auth";
import { pickFiles } from "@/features/files";
import { showError } from "@/lib/form-errors";

import { useAvatar } from "../hooks/use-avatar";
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
      <AvatarMenu />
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

function AvatarMenu() {
  const user = useCurrentUser();
  const avatar = useAvatar();
  const choose = async () => {
    const [file] = await pickFiles({ accept: "image/*" });
    if (file) await avatar.upload(file);
  };

  return (
    <DropdownMenu>
      <DropdownMenuTrigger
        aria-label="Change picture"
        disabled={avatar.isPending}
        className="mt-1 rounded-full outline-none hover:opacity-90 focus-visible:ring-2 focus-visible:ring-ring disabled:opacity-60"
      >
        <PersonAvatar person={user} className="size-14 text-xl" />
      </DropdownMenuTrigger>
      <DropdownMenuContent align="start">
        <DropdownMenuItem onSelect={() => void choose()}>Upload a picture</DropdownMenuItem>
        {user.avatar_id && (
          <DropdownMenuItem variant="destructive" onSelect={avatar.remove}>
            Remove picture
          </DropdownMenuItem>
        )}
      </DropdownMenuContent>
    </DropdownMenu>
  );
}
