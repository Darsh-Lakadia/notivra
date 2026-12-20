import { z } from "zod";

export const workspaceNameSchema = z.object({
  name: z.string().trim().min(1, "Enter a name.").max(100, "Use at most 100 characters."),
});

export const inviteSchema = z.object({
  email: z.email("Enter an email address, such as name@example.com."),
  role: z.enum(["admin", "member", "guest"]),
});
