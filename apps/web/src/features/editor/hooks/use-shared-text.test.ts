import { describe, expect, it } from "vitest";
import * as Y from "yjs";

import { follow, replaceDifference } from "./use-shared-text";

function textOf(value: string): Y.Text {
  const text = new Y.Doc().getText("title");
  text.insert(0, value);
  return text;
}

describe("replaceDifference", () => {
  it.each([
    ["", "Plans"],
    ["Plans", ""],
    ["Plans", "Plan"],
    ["Plan B", "Plan A and B"],
    ["aaa", "aa"],
    ["aa", "aaa"],
    ["😀 party", "😁 party"],
    ["party 😀", "party 😁"],
  ])("changes %j to %j", (before, after) => {
    const text = textOf(before);
    replaceDifference(text, after);
    expect(text.toJSON()).toBe(after);
  });

  it("keeps what somebody else typed at the same time", () => {
    const mine = textOf("Summer plans");
    const theirs = new Y.Doc();
    Y.applyUpdate(theirs, Y.encodeStateAsUpdate(mine.doc!));
    replaceDifference(mine, "Our summer plans");
    replaceDifference(theirs.getText("title"), "Summer plans 2027");
    Y.applyUpdate(theirs, Y.encodeStateAsUpdate(mine.doc!));
    expect(theirs.getText("title").toJSON()).toBe("Our summer plans 2027");
  });
});

describe("follow", () => {
  it.each([
    ["an insertion before it", [{ insert: "ab" }], 5, 7],
    ["an insertion after it", [{ retain: 6 }, { insert: "ab" }], 5, 5],
    ["an insertion right at it", [{ retain: 5 }, { insert: "ab" }], 5, 5],
    ["a deletion before it", [{ delete: 2 }], 5, 3],
    ["a deletion around it", [{ retain: 3 }, { delete: 9 }], 5, 3],
    ["a replacement before it", [{ retain: 1 }, { insert: "xyz" }, { delete: 1 }], 5, 7],
  ])("keeps the cursor in place after %s", (_, delta, before, after) => {
    expect(follow(before, delta)).toBe(after);
  });
});
