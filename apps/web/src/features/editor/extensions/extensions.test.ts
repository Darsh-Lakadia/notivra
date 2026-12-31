import { Editor, getSchema } from "@tiptap/core";
import { prosemirrorToYXmlFragment } from "@tiptap/y-tiptap";
import { afterEach, describe, expect, it } from "vitest";
import * as Y from "yjs";

import { toMarkdown } from "../utils/to-markdown";

import { looksLikeMarkdown } from "./markdown-paste";

import { editingExtensions, schemaExtensions } from ".";

const schema = getSchema(schemaExtensions);

const editors: Editor[] = [];
// An editor left open checks the page after a timeout, when the page may be gone.
afterEach(() => editors.splice(0).forEach((editor) => editor.destroy()));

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
        "databaseView",
        "details",
        "detailsContent",
        "detailsSummary",
        "doc",
        "file",
        "hardBreak",
        "heading",
        "horizontalRule",
        "image",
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
        "video",
      ]
    `);
    expect(Object.keys(schema.marks).sort()).toMatchInlineSnapshot(`
      [
        "bold",
        "code",
        "comment",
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
    expect(schema.nodes.databaseView!.spec.attrs).toHaveProperty("id");
    for (const name of ["image", "video", "file"]) {
      expect(schema.nodes[name]!.spec.attrs).toHaveProperty("fileId");
    }
  });
});

describe("pasted pictures", () => {
  const pasteHtml = (html: string) => {
    const editor = new Editor({ extensions: schemaExtensions });
    editors.push(editor);
    editor.commands.setContent(html);
    return editor.getJSON().content ?? [];
  };

  it("keep addresses from other websites that use https", () => {
    const [image] = pasteHtml('<img src="https://example.com/a.png" alt="A cat">');
    expect(image).toMatchObject({
      type: "image",
      attrs: { src: "https://example.com/a.png", caption: "A cat", fileId: null },
    });
  });

  it.each(["javascript:alert(1)", "http://example.com/a.png", "data:image/png;base64,AAAA"])(
    "drop %s",
    (src) => {
      const [image] = pasteHtml(`<img src="${src}">`);
      expect(image).toMatchObject({ type: "image", attrs: { src: null, fileId: null } });
    },
  );

  it("keep the file of a copied block", () => {
    const [image] = pasteHtml('<img src="https://x/api/v1/files/f1/content" data-file="f1">');
    expect(image).toMatchObject({ attrs: { fileId: "f1", src: null } });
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
    editors.push(editor);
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
        { type: "image", attrs: { fileId: "f1", caption: "Beach" } },
        { type: "file", attrs: { fileId: "f2", name: "plan.pdf", size: 10 } },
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

      ![Beach](http://localhost:3000/api/v1/files/f1/content)

      [plan.pdf](http://localhost:3000/api/v1/files/f2/content)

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
