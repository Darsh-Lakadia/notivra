import { NextRequest } from "next/server";
import { describe, expect, it } from "vitest";

import { contentSecurityPolicy, proxy } from "./proxy";

const directive = (policy: string, name: string) =>
  policy.split("; ").find((part) => part.startsWith(`${name} `));

describe("proxy", () => {
  it("sends visitors without a session to the login page", () => {
    const response = proxy(new NextRequest("http://app.test/w/1/2?x=1"));

    expect(response.status).toBe(307);
    expect(response.headers.get("location")).toBe(
      "http://app.test/login?next=%2Fw%2F1%2F2%3Fx%3D1",
    );
  });

  it("gives pages a policy with a new nonce each time", () => {
    const first = proxy(new NextRequest("http://app.test/login"));
    const second = proxy(new NextRequest("http://app.test/login"));

    const policy = first.headers.get("Content-Security-Policy") ?? "";
    expect(directive(policy, "script-src")).toMatch(/'nonce-[\w+/=]+' 'strict-dynamic'/);
    expect(second.headers.get("Content-Security-Policy")).not.toBe(policy);
  });

  it("lets signed-in people through", () => {
    const request = new NextRequest("http://app.test/home", { headers: { cookie: "sid=x" } });

    expect(proxy(request).headers.get("Content-Security-Policy")).toBeTruthy();
  });
});

describe("contentSecurityPolicy", () => {
  it("allows no plugins, frames or inline scripts", () => {
    const policy = contentSecurityPolicy("abc");

    expect(directive(policy, "object-src")).toBe("object-src 'none'");
    expect(directive(policy, "frame-ancestors")).toBe("frame-ancestors 'none'");
    expect(directive(policy, "script-src")).not.toContain("unsafe-inline");
  });
});
