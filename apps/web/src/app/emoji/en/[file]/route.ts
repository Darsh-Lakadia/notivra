import data from "emojibase-data/en/data.json";
import messages from "emojibase-data/en/messages.json";

// Served by ourselves instead of a CDN, which would see every visitor.
const files = { "data.json": data, "messages.json": messages };

export const dynamic = "force-static";
export const dynamicParams = false;

export function generateStaticParams() {
  return Object.keys(files).map((file) => ({ file }));
}

export async function GET(_request: Request, { params }: RouteContext<"/emoji/en/[file]">) {
  const { file } = await params;
  return Response.json(files[file as keyof typeof files], {
    headers: { "Cache-Control": "public, max-age=86400" },
  });
}
