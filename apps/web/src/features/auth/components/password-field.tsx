"use client";

import { type ComponentProps, useState } from "react";

import { TextField } from "@/components/shared/text-field";
import { Button } from "@/components/ui/button";

type PasswordFieldProps = Omit<ComponentProps<typeof TextField>, "label" | "type"> & {
  label?: string;
};

export function PasswordField({ label = "Password", ...props }: PasswordFieldProps) {
  const [visible, setVisible] = useState(false);

  return (
    <TextField
      {...props}
      label={label}
      type={visible ? "text" : "password"}
      action={
        <Button
          type="button"
          variant="ghost"
          size="sm"
          aria-label={visible ? "Hide password" : "Show password"}
          onClick={() => setVisible(!visible)}
        >
          {visible ? "Hide" : "Show"}
        </Button>
      }
    />
  );
}
