import { completeFile, createFile, signFileParts } from "@/lib/api/generated/sdk.gen";
import type { FileResponse } from "@/lib/api/generated/types.gen";
import { getProblem } from "@/lib/api/problem";

const PARTS_AT_ONCE = 3;
const MAX_ATTEMPTS = 8;
const MAX_WAIT = 30_000;

interface Upload {
  id: string;
  pageId: string;
  file: File;
  signal: AbortSignal;
  /** Called with the number of bytes that arrived. */
  onProgress: (sent: number) => void;
}

/**
 * Sends a file straight to the storage. Survives interruptions: it waits for the connection, and
 * large files go on with the parts that are missing. Calling it again with the same ID does too.
 */
export async function uploadFile({
  id,
  pageId,
  file,
  signal,
  onProgress,
}: Upload): Promise<FileResponse> {
  const start = async () => {
    const { data } = await createFile({
      body: { id, page_id: pageId, name: file.name || "Untitled", size_bytes: file.size },
      signal,
      throwOnError: true,
    });
    return data;
  };

  const { parts } = await persist(signal, async () => {
    const upload = await start();
    if (upload.url) await send(upload.url, file, signal, onProgress);
    return upload;
  });
  if (parts) await sendParts(parts.part_size, parts.received);

  return persist(signal, async () => {
    const { data } = await completeFile({
      path: { file_id: id },
      body: { content_type: file.type },
      signal,
      throwOnError: true,
    });
    return data;
  });

  async function sendParts(partSize: number, received: number[]) {
    const sent = new Map(received.map((number) => [number, sizeOf(number)]));
    const missing = Array.from(
      { length: Math.ceil(file.size / partSize) },
      (_, index) => index + 1,
    ).filter((number) => !sent.has(number));
    const report = () => onProgress([...sent.values()].reduce((sum, size) => sum + size, 0));

    function sizeOf(number: number) {
      return Math.min(partSize, file.size - (number - 1) * partSize);
    }
    async function work() {
      for (let number = missing.shift(); number; number = missing.shift()) {
        const current = number;
        const from = (current - 1) * partSize;
        const part = file.slice(from, from + partSize);
        await persist(signal, async () => {
          // A new address for each attempt, because they expire.
          const { data } = await signFileParts({
            path: { file_id: id },
            body: { numbers: [current] },
            signal,
            throwOnError: true,
          });
          await send(data[0]!.url, part, signal, (bytes) => {
            sent.set(current, bytes);
            report();
          });
        });
      }
    }
    report();
    await Promise.all(Array.from({ length: PARTS_AT_ONCE }, work));
  }
}

/** Try again with growing pauses, except when the API refused for good. */
async function persist<T>(signal: AbortSignal, action: () => Promise<T>): Promise<T> {
  for (let attempt = 1; ; attempt++) {
    try {
      return await action();
    } catch (error) {
      signal.throwIfAborted();
      const status = getProblem(error)?.status;
      const isFinal = status !== undefined && status < 500 && status !== 429;
      if (isFinal || attempt === MAX_ATTEMPTS) throw error;
    }
    if (navigator.onLine) await pause(Math.min(1000 * 2 ** (attempt - 1), MAX_WAIT), signal);
    else {
      await nextOnline(signal);
      attempt = 0;
    }
  }
}

/** `fetch` cannot tell how much of a body was sent. */
function send(
  url: string,
  body: Blob,
  signal: AbortSignal,
  onProgress: (sent: number) => void,
): Promise<void> {
  return new Promise((resolve, reject) => {
    const request = new XMLHttpRequest();
    const abort = () => request.abort();
    const fail = () => reject(new Error("The storage could not be reached."));
    request.open("PUT", url);
    request.upload.onprogress = ({ loaded }) => onProgress(loaded);
    request.onload = () => {
      if (request.status !== 200) return fail();
      onProgress(body.size);
      resolve();
    };
    request.onerror = fail;
    request.onabort = fail;
    request.onloadend = () => signal.removeEventListener("abort", abort);
    signal.addEventListener("abort", abort);
    request.send(body);
  });
}

function pause(duration: number, signal: AbortSignal): Promise<void> {
  return new Promise((resolve, reject) => {
    const stop = () => {
      clearTimeout(timer);
      reject(signal.reason as Error);
    };
    const timer = setTimeout(() => {
      signal.removeEventListener("abort", stop);
      resolve();
    }, duration);
    signal.addEventListener("abort", stop, { once: true });
  });
}

function nextOnline(signal: AbortSignal): Promise<void> {
  return new Promise((resolve, reject) => {
    const finish = () => {
      window.removeEventListener("online", finish);
      signal.removeEventListener("abort", finish);
      if (signal.aborted) reject(signal.reason as Error);
      else resolve();
    };
    window.addEventListener("online", finish);
    signal.addEventListener("abort", finish);
  });
}
