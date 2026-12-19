import { describe, expect, it, vi } from "vitest";

import { getServerEnv } from "./env.server";

describe("getServerEnv", () => {
  it("returns the validated configuration", () => {
    vi.stubEnv("API_INTERNAL_URL", "http://api:8000");

    expect(getServerEnv()).toEqual({ API_INTERNAL_URL: "http://api:8000" });
  });

  it.each([undefined, "", "api:8000", "ftp://api"])("rejects %s", (value) => {
    vi.stubEnv("API_INTERNAL_URL", value);

    expect(() => getServerEnv()).toThrow(/API_INTERNAL_URL/);
  });
});
