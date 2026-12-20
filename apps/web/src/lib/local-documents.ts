/**
 * The content of pages is also kept in the browser (IndexedDB), so that it opens at once and can be
 * edited without a connection. Each person has their own copies on a shared computer.
 */

const DATABASE_PREFIX = "page:";
const UNSAVED_PREFIX = "unsaved:";

export const localDocumentName = (userId: string, pageId: string) =>
  `${DATABASE_PREFIX}${userId}:${pageId}`;

const unsavedKey = (userId: string, pageId: string) => `${UNSAVED_PREFIX}${userId}:${pageId}`;

// localStorage, because it is written before the next line runs. The tab can close at any moment.

/** Remember that the local copy has changes that the server has not confirmed. */
export function markUnsaved(userId: string, pageId: string, owner: string): void {
  localStorage.setItem(unsavedKey(userId, pageId), owner);
}

/** Who has made the last unsaved change, or null when there is none. */
export function getUnsaved(userId: string, pageId: string): string | null {
  return localStorage.getItem(unsavedKey(userId, pageId));
}

export function clearUnsaved(userId: string, pageId: string): void {
  localStorage.removeItem(unsavedKey(userId, pageId));
}

export function listUnsaved(userId: string): string[] {
  const prefix = unsavedKey(userId, "");
  return Object.keys(localStorage)
    .filter((key) => key.startsWith(prefix))
    .map((key) => key.slice(prefix.length));
}

/** After signing out. Copies with unsaved changes stay until the person comes back. */
export async function deleteLocalDocuments(userId: string): Promise<void> {
  const unsaved = new Set(listUnsaved(userId).map((pageId) => localDocumentName(userId, pageId)));
  const databases = await indexedDB.databases();
  for (const { name } of databases) {
    if (name?.startsWith(localDocumentName(userId, "")) && !unsaved.has(name)) {
      indexedDB.deleteDatabase(name);
    }
  }
}
