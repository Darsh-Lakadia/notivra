import { z } from "zod";

import type {
  ChangeEmailRequest,
  ChangePasswordRequest,
  EmailRequest,
  LoginRequest,
  RegisterRequest,
} from "@/lib/api/generated/types.gen";

// The limits repeat the API's, which has the last word, with messages written for people.
const email = z.email("Enter an email address, such as name@example.com.");
const newPassword = z
  .string()
  .min(12, "Use at least 12 characters.")
  .max(128, "Use at most 128 characters.");
const currentPassword = z
  .string()
  .min(1, "Enter your password.")
  .max(128, "Use at most 128 characters.");

export const displayNameSchema = z
  .string()
  .trim()
  .min(1, "Enter your name.")
  .max(100, "Use at most 100 characters.");

export const registerSchema = z.object({
  display_name: displayNameSchema,
  email,
  password: newPassword,
}) satisfies z.ZodType<RegisterRequest>;

export const loginSchema = z.object({
  email,
  password: currentPassword,
}) satisfies z.ZodType<LoginRequest>;

export const emailSchema = z.object({ email }) satisfies z.ZodType<EmailRequest>;

export const resetPasswordSchema = z.object({ password: newPassword });

export const changePasswordSchema = z.object({
  current_password: currentPassword,
  new_password: newPassword,
}) satisfies z.ZodType<ChangePasswordRequest>;

export const changeEmailSchema = z.object({
  email,
  password: currentPassword,
}) satisfies z.ZodType<ChangeEmailRequest>;

export const passwordSchema = z.object({ password: currentPassword });
