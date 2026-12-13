import { useCallback, useEffect, useRef, useState } from "react";
import { getDocument, uploadDocument } from "../api/client";
import { ApiError } from "../api/errors";
import type { Document } from "../api/types";

export const MAX_ATTACHMENTS = 5;
const POLL_INTERVAL_MS = 1500;

export interface Attachment {
  /** Local key; the server id is only known after the upload answers. */
  key: string;
  filename: string;
  mimeType: string;
  size: number;
  /** Blob URL of the chosen file, for the thumbnail and the opened file. Local only: it is
   * never stored or sent, and whoever holds it last revokes it. */
  previewUrl: string;
  document: Document | null;
  /** Set when the upload request itself failed. */
  uploadError: Error | null;
}

export interface Attachments {
  items: readonly Attachment[];
  /** Ids of documents that are ready to be asked about. */
  readyIds: readonly string[];
  hasPending: boolean;
  add: (file: File) => void;
  remove: (key: string) => void;
  /** Hands the ready items, with their preview URLs, to the message being sent. Files that
   * failed stay in the list: they were not sent. */
  take: () => readonly Attachment[];
  clear: () => void;
}

const isSettled = (document: Document) => document.status !== "pending";

/** Uploads files and polls each one until it is ready or failed. */
export function useAttachments(): Attachments {
  const [items, setItems] = useState<readonly Attachment[]>([]);
  const counterRef = useRef(0);
  const controllerRef = useRef<AbortController | null>(null);
  const itemsRef = useRef<readonly Attachment[]>([]);
  itemsRef.current = items;

  // Created inside the effect so that StrictMode's mount/unmount/mount does not leave
  // the component holding an already aborted controller.
  useEffect(() => {
    const controller = new AbortController();
    controllerRef.current = controller;
    return () => controller.abort();
  }, []);

  // What is still in the list when the composer goes away has no other owner.
  useEffect(
    () => () => {
      for (const item of itemsRef.current) URL.revokeObjectURL(item.previewUrl);
    },
    [],
  );

  const patch = useCallback((key: string, change: Partial<Attachment>) => {
    setItems((current) =>
      current.map((item) => (item.key === key ? { ...item, ...change } : item)),
    );
  }, []);

  const poll = useCallback(
    async (key: string, docId: string) => {
      const signal = controllerRef.current?.signal;
      if (signal === undefined) return;
      for (;;) {
        await new Promise((resolve) => setTimeout(resolve, POLL_INTERVAL_MS));
        if (signal.aborted) return;
        const document = await getDocument(docId, signal);
        patch(key, { document });
        if (isSettled(document)) return;
      }
    },
    [patch],
  );

  const add = useCallback(
    (file: File) => {
      const signal = controllerRef.current?.signal;
      if (signal === undefined) return;
      counterRef.current += 1;
      const key = `file-${counterRef.current}`;
      setItems((current) => [
        ...current,
        {
          key,
          filename: file.name,
          mimeType: file.type,
          size: file.size,
          previewUrl: URL.createObjectURL(file),
          document: null,
          uploadError: null,
        },
      ]);
      uploadDocument(file, signal)
        .then((document) => {
          patch(key, { document });
          return isSettled(document) ? undefined : poll(key, document.doc_id);
        })
        .catch((error: unknown) => {
          if (signal.aborted) return;
          const failure = error instanceof Error ? error : new Error(String(error));
          patch(key, { uploadError: failure });
        });
    },
    [patch, poll],
  );

  const remove = useCallback((key: string) => {
    const removed = itemsRef.current.find((item) => item.key === key);
    if (removed !== undefined) URL.revokeObjectURL(removed.previewUrl);
    setItems((current) => current.filter((item) => item.key !== key));
  }, []);
  const take = useCallback(() => {
    const isReady = (item: Attachment) => item.document?.status === "ready";
    const taken = itemsRef.current.filter(isReady);
    setItems((current) => current.filter((item) => !isReady(item)));
    return taken;
  }, []);
  const clear = useCallback(() => {
    for (const item of itemsRef.current) URL.revokeObjectURL(item.previewUrl);
    setItems([]);
  }, []);

  const readyIds = items.flatMap((item) =>
    item.document?.status === "ready" ? [item.document.doc_id] : [],
  );
  const hasPending = items.some(
    (item) => item.uploadError === null && item.document?.status !== "ready" &&
      item.document?.status !== "failed",
  );
  return { items, readyIds, hasPending, add, remove, take, clear };
}

export function isUnauthorized(error: Error | null): boolean {
  return error instanceof ApiError && error.status === 401;
}
