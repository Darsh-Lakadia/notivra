import { http, HttpResponse } from "msw";
import { expect, it } from "vitest";

import { server } from "../../../tests/msw-server";

import { uploadFile } from "./upload";

// What the bucket's CORS rules allow.
const CORS = {
  "Access-Control-Allow-Origin": "*",
  "Access-Control-Allow-Methods": "PUT",
  "Access-Control-Allow-Headers": "*",
};

const FILE = { id: "f1", name: "a.pdf", size_bytes: 10, content_type: "application/pdf" };

it("sends only the missing parts, and tries a failed one again", async () => {
  const sent: number[] = [];
  let failures = 1;
  server.use(
    // Part 1 arrived before the interruption.
    http.post("*/api/v1/files", () =>
      HttpResponse.json({ url: null, parts: { part_size: 4, received: [1] } }, { status: 201 }),
    ),
    http.post("*/api/v1/files/f1/parts", async ({ request }) => {
      const { numbers } = (await request.json()) as { numbers: number[] };
      return HttpResponse.json(
        numbers.map((number) => ({ number, url: `https://storage.test/part/${number}` })),
      );
    }),
    http.options(
      "https://storage.test/part/:number",
      () => new HttpResponse(null, { headers: CORS }),
    ),
    http.put("https://storage.test/part/:number", async ({ params, request }) => {
      const number = Number(params.number);
      if (number === 2 && failures-- > 0) {
        return new HttpResponse(null, { status: 500, headers: CORS });
      }
      expect((await request.arrayBuffer()).byteLength).toBe(number === 3 ? 2 : 4);
      sent.push(number);
      return new HttpResponse(null, { status: 200, headers: CORS });
    }),
    http.post("*/api/v1/files/f1/complete", () => HttpResponse.json(FILE)),
  );
  const progress: number[] = [];

  const uploaded = await uploadFile({
    id: "f1",
    pageId: "p1",
    file: new File(["0123456789"], "a.pdf", { type: "application/pdf" }),
    signal: new AbortController().signal,
    onProgress: (bytes) => progress.push(bytes),
  });

  expect(uploaded).toEqual(FILE);
  expect(sent.sort()).toEqual([2, 3]);
  expect(progress.at(-1)).toBe(10);
});

it("gives up when the API refuses the file", async () => {
  server.use(
    http.post("*/api/v1/files", () =>
      HttpResponse.json(
        { title: "Unprocessable", status: 422, code: "file_too_large", detail: "Too large." },
        { status: 422 },
      ),
    ),
  );

  await expect(
    uploadFile({
      id: "f1",
      pageId: "p1",
      file: new File(["x"], "a.png"),
      signal: new AbortController().signal,
      onProgress: () => {},
    }),
  ).rejects.toMatchObject({ code: "file_too_large" });
});
