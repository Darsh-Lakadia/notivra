"use client";

import { type ComponentProps, useState } from "react";

import { TextField } from "@/components/shared/text-field";
import { Button } from "@/components/ui/button";

export function PasswordField(props: Omit<ComponentProps<typeof TextField>, "label" | "type">) {
  const [visible, setVisible] = useState(false);

  return (
    <TextField
      {...props}
      label="Password"
      type={visible ? "text" : "password"}
      action={
        <Button
          type="button"
          variant="ghost"
          aria-label={visible ? "Hide password" : "Show password"}
          onClick={() => setVisible(!visible)}
        >
          {visible ? "Hide" : "Show"}
        </Button>
      }
    />
  );
}
