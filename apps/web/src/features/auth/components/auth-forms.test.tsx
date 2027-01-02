import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { http, HttpResponse } from "msw";
import type { ReactElement } from "react";
import { beforeEach, describe, expect, it, vi } from "vitest";

import { server } from "../../../../tests/msw-server";

import { LoginForm } from "./login-form";
import { RegisterForm } from "./register-form";
import { VerifyEmail } from "./verify-email";

const router = vi.hoisted(() => ({ replace: vi.fn(), refresh: vi.fn() }));
vi.mock("next/navigation", () => ({ useRouter: () => router }));

function renderWithQuery(element: ReactElement) {
  render(<QueryClientProvider client={new QueryClient()}>{element}</QueryClientProvider>);
}

const problem = (status: number, code: string, detail: string, errors?: object[]) =>
  HttpResponse.json({ title: "Problem", status, code, detail, errors }, { status });

async function fill(values: Record<string, string>) {
  for (const [label, value] of Object.entries(values)) {
    await userEvent.type(screen.getByLabelText(label), value);
  }
}

beforeEach(() => {
  router.replace.mockReset();
  window.location.hash = "";
});

describe("RegisterForm", () => {
  const valid = { Name: "Ada", Email: "ada@example.com", Password: "correct horse battery" };
  const submit = () => userEvent.click(screen.getByRole("button", { name: "Create account" }));

  it("explains what is missing without asking the server", async () => {
    renderWithQuery(<RegisterForm />);
    await fill({ Email: "ada", Password: "short" });
    await submit();

    expect(await screen.findByText("Enter your name.")).toBeVisible();
    expect(screen.getByLabelText("Email")).toBeInvalid();
    expect(screen.getByLabelText("Password")).toHaveAccessibleDescription(
      /Use at least 12 characters/,
    );
  });

  it("sends the form and shows where to look next", async () => {
    let body: unknown;
    server.use(
      http.post("/api/v1/auth/register", async ({ request }) => {
        body = await request.json();
        return HttpResponse.json(null, { status: 202 });
      }),
    );
    renderWithQuery(<RegisterForm />);
    await fill(valid);
    await submit();

    expect(await screen.findByRole("heading", { name: "Check your inbox" })).toBeVisible();
    expect(screen.getByText("ada@example.com")).toBeVisible();
    expect(body).toEqual({
      display_name: "Ada",
      email: "ada@example.com",
      password: "correct horse battery",
    });
  });

  it("puts a server error next to its field and keeps what was typed", async () => {
    server.use(
      http.post("/api/v1/auth/register", () =>
        problem(422, "validation_failed", "The request is invalid.", [
          { pointer: "/body/email", code: "value_error", message: "This domain takes no email." },
        ]),
      ),
    );
    renderWithQuery(<RegisterForm />);
    await fill(valid);
    await submit();

    expect(await screen.findByText("This domain takes no email.")).toBeVisible();
    expect(screen.getByLabelText("Email")).toHaveValue("ada@example.com");
  });

  it("says so when the server cannot be reached", async () => {
    server.use(http.post("/api/v1/auth/register", () => HttpResponse.error()));
    renderWithQuery(<RegisterForm />);
    await fill(valid);
    await submit();

    expect(await screen.findByText(/could not be reached/)).toBeVisible();
  });
});

describe("LoginForm", () => {
  async function logIn() {
    renderWithQuery(<LoginForm next="/home" />);
    await fill({ Email: "ada@example.com", Password: "secret" });
    await userEvent.click(screen.getByRole("button", { name: "Log in" }));
  }

  it("continues to the requested page", async () => {
    server.use(
      http.post("/api/v1/auth/login", () =>
        HttpResponse.json({
          id: "01a28dd5-c262-7634-b59b-7adf84468ebf",
          email: "ada@example.com",
          display_name: "Ada",
        }),
      ),
    );
    await logIn();

    await vi.waitFor(() => expect(router.replace).toHaveBeenCalledWith("/home"));
  });

  it("shows wrong credentials", async () => {
    server.use(
      http.post("/api/v1/auth/login", () =>
        problem(401, "invalid_credentials", "The email address or password is wrong."),
      ),
    );
    await logIn();

    expect(await screen.findByRole("alert")).toHaveTextContent(
      "The email address or password is wrong.",
    );
    expect(router.replace).not.toHaveBeenCalled();
  });

  it("offers a new email when the address is not verified", async () => {
    server.use(
      http.post("/api/v1/auth/login", () => problem(403, "email_not_verified", "Verify first.")),
      http.post("/api/v1/auth/resend-verification", () => HttpResponse.json(null, { status: 202 })),
    );
    await logIn();
    await userEvent.click(await screen.findByRole("button", { name: "Send the email again" }));

    expect(await screen.findByText(/^Sent\./)).toBeVisible();
  });
});

// Submitted before the page's script runs, a form without a method would put the password in
// the address, and so in the history and in server logs.
it.each([
  ["RegisterForm", () => <RegisterForm />, "Create account"],
  ["LoginForm", () => <LoginForm next="/home" />, "Log in"],
])("%s never sends the password in the address", (_name, form, button) => {
  renderWithQuery(form());

  expect(screen.getByRole("button", { name: button }).closest("form")).toHaveAttribute(
    "method",
    "post",
  );
});

describe("VerifyEmail", () => {
  it("uses the token only after a click", async () => {
    const tokens: unknown[] = [];
    server.use(
      http.post("/api/v1/auth/verify-email", async ({ request }) => {
        tokens.push(await request.json());
        return new HttpResponse(null, { status: 204 });
      }),
    );
    window.location.hash = "#token=abc-123";
    renderWithQuery(<VerifyEmail />);
    const button = await screen.findByRole("button", { name: "Verify email address" });
    expect(tokens).toEqual([]);

    await userEvent.click(button);

    expect(await screen.findByRole("link", { name: "Log in" })).toBeVisible();
    expect(tokens).toEqual([{ token: "abc-123" }]);
  });

  it.each(["", "#token=used"])("offers a new link when %j does not work", async (hash) => {
    server.use(
      http.post("/api/v1/auth/verify-email", () => problem(422, "invalid_token", "Expired.")),
    );
    window.location.hash = hash;
    renderWithQuery(<VerifyEmail />);
    if (hash) await userEvent.click(screen.getByRole("button", { name: "Verify email address" }));

    expect(await screen.findByRole("button", { name: "Send a new link" })).toBeVisible();
  });
});
