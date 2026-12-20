import { Editor, getSchema } from "@tiptap/core";
import { prosemirrorToYXmlFragment } from "@tiptap/y-tiptap";
import { describe, expect, it } from "vitest";
import * as Y from "yjs";

import { toMarkdown } from "../utils/to-markdown";

import { looksLikeMarkdown } from "./markdown-paste";

import { editingExtensions, schemaExtensions } from ".";

const schema = getSchema(schemaExtensions);

describe("the schema", () => {
  it("has the blocks that stored pages consist of", () => {
    // Pages in the database use these names. Removing or renaming one deletes content, and the API
    // reads some of them too (apps/api/app/modules/documents/content.py).
    expect(Object.keys(schema.nodes).sort()).toMatchInlineSnapshot(`
      [
        "blockquote",
        "bulletList",
        "callout",
        "codeBlock",
        "details",
        "detailsContent",
        "detailsSummary",
        "doc",
        "hardBreak",
        "heading",
        "horizontalRule",
        "listItem",
        "mention",
        "orderedList",
        "pageLink",
        "pageMention",
        "paragraph",
        "table",
        "tableCell",
        "tableHeader",
        "tableRow",
        "taskItem",
        "taskList",
        "text",
      ]
    `);
    expect(Object.keys(schema.marks).sort()).toMatchInlineSnapshot(`
      [
        "bold",
        "code",
        "highlight",
        "italic",
        "link",
        "strike",
        "textColor",
        "underline",
      ]
    `);
  });

  it("keeps the attributes that the API reads", () => {
    expect(schema.nodes.mention!.spec.attrs).toHaveProperty("id");
    expect(schema.nodes.pageMention!.spec.attrs).toHaveProperty("id");
    expect(schema.nodes.pageLink!.spec.attrs).toHaveProperty("id");
  });
});

const MARKDOWN = `# Trip

Some **bold**, *italic* and \`code\` with a [link](https://example.com).

- one
- two
  - nested

1. first
2. second

- [x] done
- [ ] open

> A quote

\`\`\`typescript
const a = 1;
\`\`\`

| Day | Plan |
| --- | --- |
| Monday | Beach |

---

The end`;

describe("Markdown", () => {
  const paste = (markdown: string) => {
    const editor = new Editor({
      extensions: [...schemaExtensions, ...editingExtensions(new Y.Doc())],
    });
    editor.commands.insertContent(markdown, { contentType: "markdown" });
    return editor;
  };

  it("becomes blocks, and the other way round", () => {
    const editor = paste(MARKDOWN);
    const types = editor.state.doc.content.content.map((node) => node.type.name);
    expect(types).toEqual([
      "heading",
      "paragraph",
      "bulletList",
      "orderedList",
      "taskList",
      "blockquote",
      "codeBlock",
      "table",
      "horizontalRule",
      "paragraph",
    ]);

    const content = new Y.Doc().getXmlFragment("default");
    prosemirrorToYXmlFragment(editor.state.doc, content);
    const again = paste(toMarkdown("Title", content).replace("# Title\n\n", "").trim());
    expect(again.getJSON()).toEqual(editor.getJSON());
  });

  it("exports blocks that Markdown does not have", () => {
    const doc = schema.nodeFromJSON({
      type: "doc",
      content: [
        {
          type: "callout",
          attrs: { icon: "🔥" },
          content: [{ type: "paragraph", content: [{ type: "text", text: "Hot" }] }],
        },
        {
          type: "details",
          content: [
            { type: "detailsSummary", content: [{ type: "text", text: "More" }] },
            {
              type: "detailsContent",
              content: [{ type: "paragraph", content: [{ type: "text", text: "Hidden" }] }],
            },
          ],
        },
        {
          type: "paragraph",
          content: [
            { type: "mention", attrs: { id: "1", label: "Bob" } },
            { type: "text", text: " red", marks: [{ type: "textColor", attrs: { color: "red" } }] },
          ],
        },
      ],
    });
    const content = new Y.Doc().getXmlFragment("default");
    prosemirrorToYXmlFragment(doc, content);
    expect(toMarkdown("Page", content)).toMatchInlineSnapshot(`
      "# Page

      > 🔥 Hot

      **More**

      Hidden

      @Bob red
      "
    `);
  });

  it.each([
    "# Title",
    "- item",
    "1. item",
    "**bold** text",
    "```\ncode\n```",
    "see [a](https://b.c)",
  ])("is recognized in %j", (text) => expect(looksLikeMarkdown(text)).toBe(true));

  it.each(["Just text.", "5 - 3 = 2", "#1 in the list", "a * b * c", "snake_case_name", "C:\\a"])(
    "is not seen in %j",
    (text) => expect(looksLikeMarkdown(text)).toBe(false),
  );
});
