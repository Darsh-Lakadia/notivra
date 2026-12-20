import { expect, test } from "vitest";

import { timeAgo } from "./time-ago";

const NOW = Date.parse("2026-06-15T12:00:00Z");

test.each([
  ["2026-06-15T12:00:05Z", "just now"],
  ["2026-06-15T11:59:30Z", "just now"],
  ["2026-06-15T11:59:00Z", "1 minute ago"],
  ["2026-06-15T09:30:00Z", "2 hours ago"],
  ["2026-06-14T11:00:00Z", "yesterday"],
  ["2026-06-05T12:00:00Z", "10 days ago"],
  ["2024-06-01T12:00:00Z", "2 years ago"],
])("%s is %s", (timestamp, text) => {
  expect(timeAgo(timestamp, NOW)).toBe(text);
});
