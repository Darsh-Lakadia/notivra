import type { CreateClientConfig } from "./generated/client.gen";

/**
 * The base URL is part of every generated query key, so it must be the same on the server and in
 * the browser. Otherwise hydrated data is never found, and the internal URL leaks into the page.
 * Both therefore use relative URLs, and only the server's `fetch` knows where the API really is.
 */
export const createClientConfig: CreateClientConfig = (config) => ({
  ...config,
  baseUrl: "",
  fetch: typeof window === "undefined" ? fetchFromServer : fetchFromBrowser,
});

const fetchFromServer: typeof fetch = (input, init) => {
  if (typeof input !== "string") throw new TypeError("The generated client passes URL strings.");
  return fetch(new URL(input, process.env.API_INTERNAL_URL), init);
};

/** Proves to the API that the request comes from this app: other sites cannot read the cookie. */
const fetchFromBrowser: typeof fetch = (input, init) => {
  const token = /(?:^|; )csrf=([^;]+)/.exec(document.cookie)?.[1];
  const headers = new Headers(init?.headers);
  if (token) headers.set("X-CSRF-Token", token);
  return fetch(input, { ...init, headers });
};
