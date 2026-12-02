import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useState } from "react";
import { ApiError } from "../api/client";
import { invoiceMedia, type InvoiceMedia } from "../api/invoiceIntake";
import type { InvoiceChoice } from "../api/invoices";
import { MediaOriginal } from "./MediaOriginal";

function ReviewMedia({
  item,
  invoice,
  refresh,
}: {
  item: InvoiceMedia;
  invoice: InvoiceChoice;
  refresh: () => void;
}) {
  const current = item.current_review;
  const [readingId, setReadingId] = useState(
    current?.evidence_id ?? item.readings[0]?.evidence_id,
  );
  const reading = item.readings.find(
    (candidate) => candidate.evidence_id === readingId,
  );
  const [value, setValue] = useState(current?.value ?? reading?.text ?? "");
  const review = useMutation({
    mutationFn: () => {
      if (!reading) throw new Error("Select the reading to review.");
      return invoiceMedia.review(item.event_id, {
        expected_revision: current?.revision ?? 0,
        invoice_key: invoice.key,
        evidence_id: reading.evidence_id,
        value: value.trim(),
      });
    },
    onSuccess: refresh,
  });
  if (!item.readings.length) return null;
  const page = reading?.source_locator.match(/#page=\d+$/)?.[0] ?? "";

  return (
    <form
      className="invoice-media-form"
      onSubmit={(event) => {
        event.preventDefault();
        if (!review.isPending) review.mutate();
      }}
    >
      <MediaOriginal
        locator={`${invoiceMedia.original(item.event_id)}${page}`}
      />
      {item.readings.length > 1 && (
        <label>
          Reading
          <select
            value={readingId}
            onChange={(event) => {
              setReadingId(event.target.value);
              setValue(
                item.readings.find(
                  (candidate) => candidate.evidence_id === event.target.value,
                )?.text ?? "",
              );
            }}
          >
            {item.readings.map((candidate) => (
              <option key={candidate.evidence_id} value={candidate.evidence_id}>
                {candidate.source_locator}
              </option>
            ))}
          </select>
        </label>
      )}
      {reading && <p>Captured reading · {reading.text}</p>}
      <label>
        Reviewed reading
        <textarea
          rows={3}
          value={value}
          onChange={(event) => setValue(event.target.value)}
          required
        />
      </label>
      <button
        className="home-primary"
        type="submit"
        disabled={!value.trim() || review.isPending}
      >
        {review.isPending
          ? "Saving review…"
          : `Save review for ${invoice.invoice_id}`}
      </button>
      {review.isError && (
        <p className="local-error" role="alert">
          {review.error instanceof ApiError && review.error.status === 409
            ? "This item changed during review. Refresh the queue and reopen it."
            : "The review could not be saved. Check the selected invoice and reading."}
        </p>
      )}
    </form>
  );
}

export function InvoiceMediaReview({
  identity,
  invoice,
}: {
  identity: string;
  invoice?: InvoiceChoice;
}) {
  const client = useQueryClient();
  const key = ["invoice-media-review", identity];
  const media = useQuery({
    queryKey: key,
    queryFn: ({ signal }) => invoiceMedia.list(signal),
    retry: false,
  });
  const items = media.isError ? undefined : media.data?.items;
  const refresh = () => {
    void client.invalidateQueries({ queryKey: key });
    void client.invalidateQueries({ queryKey: ["invoice-detail", identity] });
  };
  return (
    <section aria-labelledby="invoice-media-heading">
      <header className="invoice-detail-heading">
        <div>
          <h2 id="invoice-media-heading">WhatsApp review queue</h2>
          {invoice && <p>Linking to invoice {invoice.invoice_id}</p>}
        </div>
        <button type="button" className="invoice-revise" onClick={refresh}>
          Refresh queue
        </button>
      </header>
      {!invoice && (
        <p>Select an accepted invoice to review and link a submission.</p>
      )}
      {media.isPending && <p role="status">Loading submissions…</p>}
      {media.isError && (
        <p role="alert">The review queue could not be loaded.</p>
      )}
      {items?.length === 0 && <p>No WhatsApp submissions.</p>}
      <ul className="invoice-media-list">
        {items?.map((item) => (
          <li key={item.event_id}>
            <details>
              <summary>
                <span>
                  {item.media_kind === "audio"
                    ? "Voice note"
                    : item.media_kind === "image"
                      ? "Photo"
                      : "Document"}
                </span>
                <span>
                  {item.current_review
                    ? "Reviewed"
                    : item.readings.length
                      ? "Ready for review"
                      : item.failure_category
                        ? "Needs attention"
                        : "Awaiting reading"}
                </span>
                <time dateTime={item.received_at}>
                  {new Date(item.received_at).toLocaleString()}
                </time>
              </summary>
              {(!invoice || !item.readings.length) && (
                <MediaOriginal locator={invoiceMedia.original(item.event_id)} />
              )}
              {item.current_review && (
                <p>
                  Reviewed by {item.current_review.reviewer_id} · Revision{" "}
                  {item.current_review.revision}
                </p>
              )}
              {invoice && (
                <ReviewMedia
                  key={`${invoice.key}:${item.current_review?.revision ?? 0}`}
                  item={item}
                  invoice={invoice}
                  refresh={refresh}
                />
              )}
            </details>
          </li>
        ))}
      </ul>
    </section>
  );
}
