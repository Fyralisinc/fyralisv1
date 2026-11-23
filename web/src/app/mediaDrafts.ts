// Only media drafts are persisted, explicitly scoped to the authenticated company/person.
// The existing text draft store remains in memory.
import type { MediaAttachment } from "../api/media";
export type StoredMediaDraft = {
  files: MediaAttachment[];
  form: Record<string, unknown>;
};
const NAME = "fyralis-media-drafts-v1";
const STORE = "drafts";
function database(): Promise<IDBDatabase> {
  return new Promise((resolve, reject) => {
    if (!globalThis.indexedDB) {
      reject(new Error("Local recording recovery unavailable"));
      return;
    }
    const open = indexedDB.open(NAME, 1);
    open.onupgradeneeded = () => open.result.createObjectStore(STORE);
    open.onsuccess = () => resolve(open.result);
    open.onerror = () => reject(open.error);
  });
}
export async function mediaDraft(
  scope: string,
  key: string,
  value?: StoredMediaDraft | null,
) {
  const db = await database();
  try {
    return await new Promise<StoredMediaDraft | undefined>(
      (resolve, reject) => {
        const tx = db.transaction(
          STORE,
          value === undefined ? "readonly" : "readwrite",
        );
        const store = tx.objectStore(STORE);
        const id = JSON.stringify([scope, key]);
        const op =
          value === undefined
            ? store.get(id)
            : value === null
              ? store.delete(id)
              : store.getAll();
        if (value) {
          const keys = store.getAllKeys();
          op.onsuccess = () => {
            keys.onsuccess = () => {
              const others = (op.result as StoredMediaDraft[]).filter(
                (_, i) => keys.result[i] !== id,
              );
              const bytes = [...others, value].reduce(
                (sum, draft) =>
                  sum + draft.files.reduce((n, f) => n + f.blob.size, 0),
                0,
              );
              if (others.length >= 20 || bytes > 48000000) {
                reject(new Error("Local media recovery is full"));
                tx.abort();
                return;
              }
              store.put(value, id);
            };
          };
        }
        op.onerror = () => reject(op.error);
        tx.oncomplete = () =>
          resolve(
            value === undefined
              ? (op.result as StoredMediaDraft | undefined)
              : undefined,
          );
        tx.onerror = () => reject(tx.error);
        tx.onabort = () => reject(tx.error);
      },
    );
  } finally {
    db.close();
  }
}
