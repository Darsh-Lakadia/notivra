import { z } from "zod";

import type {
  LoginRequest,
  RegisterRequest,
  ResendVerificationRequest,
} from "@/lib/api/generated/types.gen";

// The limits repeat the API's, which has the last word, with messages written for people.
const email = z.email("Enter an email address, such as name@example.com.");

export const registerSchema = z.object({
  display_name: z
    .string()
    .trim()
    .min(1, "Enter your name.")
    .max(100, "Use at most 100 characters."),
  email,
  password: z
    .string()
    .min(12, "Use at least 12 characters.")
    .max(128, "Use at most 128 characters."),
}) satisfies z.ZodType<RegisterRequest>;

export const loginSchema = z.object({
  email,
  password: z.string().min(1, "Enter your password.").max(128, "Use at most 128 characters."),
}) satisfies z.ZodType<LoginRequest>;

export const resendSchema = z.object({ email }) satisfies z.ZodType<ResendVerificationRequest>;
