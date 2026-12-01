import { z } from "zod";
import { request } from "./client";

export const mediaUpload = z
  .object({
    upload_id: z.string(),
    state: z.literal("captured"),
    kind: z.enum(["audio", "image", "pdf"]),
    content_digest: z.string(),
    original_url: z.string().startsWith("/media/uploads/"),
  })
  .strict();
export const mediaStatus = z
  .object({
    submission_id: z.string(),
    state: z.enum(["queued", "processing", "blocked", "published"]),
    understanding_state: z.enum(["none", "pending", "blocked", "complete"]),
    uploads: z.array(mediaUpload),
    evidence_ids: z.array(z.string()),
    issue: z.string().nullable(),
    current: z.array(
      z.object({
        investigation_id: z.string(),
        working_state: z.string().nullable(),
        next_needed: z.string().nullable(),
      }),
    ),
    question_id: z.string().nullable(),
    owner_object_id: z.string().nullable(),
    subject_object_ids: z.array(z.string()),
    occurred_at: z.string().nullable(),
    caption: z.string(),
  })
  .strict();
export type MediaStatus = z.infer<typeof mediaStatus>;
export type MediaAttachment = { id: string; name: string; blob: Blob };
export async function uploadMedia(command: string, files: MediaAttachment[]) {
  const ids: string[] = [];
  for (const file of files) {
    const id = `${command}-${file.id}`;
    const receipt = mediaUpload.parse(
      await request(`/media/uploads/${encodeURIComponent(id)}`, {
        method: "PUT",
        headers: {
          "Content-Type": "application/octet-stream",
          "X-File-Name": encodeURIComponent(file.name),
        },
        body: file.blob,
      }),
    );
    if (receipt.upload_id !== id)
      throw new Error("Upload receipt differs from the original");
    ids.push(id);
  }
  return ids;
}
export async function submitMedia(value: Record<string, unknown>) {
  return mediaStatus.parse(
    await request("/media/contributions", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(value),
    }),
  );
}
