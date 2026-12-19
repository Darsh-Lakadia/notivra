import { z } from "zod";

const schema = z.object({
  /** Where the Next.js server reaches the API, such as http://api:8000. */
  API_INTERNAL_URL: z.url({ protocol: /^https?$/ }),
});

/** Server-only configuration, read at run time so that one image works in every environment. */
export function getServerEnv(): z.infer<typeof schema> {
  return schema.parse(process.env);
}
