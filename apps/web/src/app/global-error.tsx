"use client";

import ErrorPage from "./error";

import "@/styles/globals.css";

/** Shown when the root layout itself fails, so it has to render its own document. */
export default function GlobalError(props: { error: Error; reset: () => void }) {
  return (
    <html lang="en">
      <body>
        <title>Something went wrong</title>
        <ErrorPage {...props} />
      </body>
    </html>
  );
}
