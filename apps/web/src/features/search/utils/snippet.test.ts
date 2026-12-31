import { expect, it } from "vitest";

import { splitSnippet } from "./snippet";

it("marks the words that matched", () => {
  expect(splitSnippet("the \ue000budget\ue001 review and \ue000budgets\ue001")).toEqual([
    { text: "the ", match: false },
    { text: "budget", match: true },
    { text: " review and ", match: false },
    { text: "budgets", match: true },
  ]);
});

it("keeps text without matches as it is", () => {
  expect(splitSnippet("plain")).toEqual([{ text: "plain", match: false }]);
});
