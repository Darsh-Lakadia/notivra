const UNITS = ["B", "KB", "MB", "GB", "TB"];

/** For example "4.2 MB". */
export function formatSize(bytes: number): string {
  const step = Math.min(
    Math.floor(Math.log(Math.max(bytes, 1)) / Math.log(1024)),
    UNITS.length - 1,
  );
  const value = bytes / 1024 ** step;
  return `${value.toLocaleString(undefined, { maximumFractionDigits: value < 10 && step > 0 ? 1 : 0 })} ${UNITS[step]}`;
}

// Image types that every browser shows. Others, such as HEIC, are offered as files.
export const IMAGE_TYPES = [
  "image/png",
  "image/jpeg",
  "image/gif",
  "image/webp",
  "image/avif",
  "image/svg+xml",
];
export const VIDEO_TYPES = ["video/mp4", "video/webm", "video/quicktime"];

export const fileUrl = (fileId: string) => `/api/v1/files/${fileId}/content`;

export const downloadUrl = (fileId: string) => `${fileUrl(fileId)}?download=true`;

/** A smaller picture of an image, or of the first page of a PDF. Made after the upload. */
export const previewUrl = (fileId: string) => `/api/v1/files/${fileId}/preview`;
