import { useRef, useState, type ReactNode } from "react";
import { useMutation, useQueryClient } from "@tanstack/react-query";
import { ApiError, request } from "../api/client";
import type { CapabilityBindingRef } from "../api/workflows";
import type { RuleValue, StaffCasePreview } from "../model";

export function RuleValues({ value }: { value: RuleValue }) {
  if (value === null) return <>None</>;
  if (Array.isArray(value))
    return value.length ? (
      <ul>
        {value.map((item, i) => (
          <li key={i}>
            <RuleValues value={item} />
          </li>
        ))}
      </ul>
    ) : (
      <>None</>
    );
  if (typeof value === "object")
    return (
      <dl>
        {Object.entries(value).map(([key, item]) => (
          <div key={key}>
            <dt>{key.replaceAll("_", " ")}</dt>
            <dd>
              <RuleValues value={item} />
            </dd>
          </div>
        ))}
      </dl>
    );
  return <>{String(value)}</>;
}

export const staffCasePath = "/work/staff-cases";

export function postStaffCase<T>(path: string, body: object) {
  return request<T>(path, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(body),
  });
}

export function useStaffCaseConfirmation(onInvalid: () => void) {
  const client = useQueryClient();
  return useMutation({
    mutationFn: (token: string) =>
      postStaffCase<{ subscription_id: string; method: CapabilityBindingRef }>(
        staffCasePath + "/confirm",
        { token },
      ),
    onSuccess: () => {
      void client.invalidateQueries({ queryKey: ["staff-case-subscriptions"] });
      void client.invalidateQueries({ queryKey: ["workflow-workspace"] });
      void client.invalidateQueries({ queryKey: ["shaurya-workspace-index"] });
      void client.invalidateQueries({ queryKey: ["workspace-attention"] });
    },
    onError: (err) => {
      if (
        err instanceof ApiError &&
        [400, 401, 403, 404, 409, 410, 422].includes(err.status)
      )
        onInvalid();
    },
    retry: false,
  });
}

function StaffCaseReview({
  review,
  children,
}: {
  review: StaffCasePreview;
  children?: ReactNode;
}) {
  return (
    <section aria-label="Exact follow-up plan">
      <h4>Review before activation</h4>
      <p>
        {review.title ?? review.method.capability_id}, version{" "}
        {review.method.capability_version}, binding{" "}
        {review.method.binding_version}
      </p>
      <RuleValues value={review.plan} />
      <p>
        Preview expires{" "}
        <time dateTime={review.expires_at}>
          {new Date(review.expires_at).toLocaleString()}
        </time>
        .
      </p>
      {children}
    </section>
  );
}

function ActivatedRules({ subscriptionId }: { subscriptionId: string }) {
  return (
    <p role="status">
      Follow-up rules activated. Open {subscriptionId} under Work to review
      cases.
    </p>
  );
}

export function StaffCaseAskPreview({
  review,
  canActivate,
}: {
  review: StaffCasePreview;
  canActivate: boolean;
}) {
  const [valid, setValid] = useState(true);
  const confirm = useStaffCaseConfirmation(() => setValid(false));
  if (confirm.data)
    return <ActivatedRules subscriptionId={confirm.data.subscription_id} />;
  if (!valid)
    return (
      <p role="alert">
        Send the start command again to review the current rules.
      </p>
    );
  return (
    <StaffCaseReview review={review}>
      {canActivate && (
        <button
          type="button"
          disabled={confirm.isPending}
          onClick={() => confirm.mutate(review.token)}
        >
          {confirm.isPending ? "Activating…" : "Activate these rules"}
        </button>
      )}
      {confirm.isError && (
        <p role="alert">
          Activation could not be confirmed. Retry the same rules.
        </p>
      )}
    </StaffCaseReview>
  );
}

export function StaffCaseActivation({
  authoringId,
  method,
}: {
  authoringId: string;
  method: CapabilityBindingRef;
}) {
  const [instruction, setInstruction] = useState("");
  const [review, setReview] = useState<StaffCasePreview>();
  const pendingId = useRef<string | null>(null);
  const preview = useMutation({
    mutationFn: (request_id: string) =>
      postStaffCase<StaffCasePreview>(staffCasePath + "/preview", {
        authoring_id: authoringId,
        instruction: instruction.trim(),
        request_id,
      }),
    onSuccess: setReview,
    onError: (err) => {
      if (err instanceof ApiError && [403, 409, 410].includes(err.status))
        pendingId.current = null;
    },
    retry: false,
  });
  const confirm = useStaffCaseConfirmation(() => {
    pendingId.current = null;
    setReview(undefined);
  });
  if (confirm.data)
    return <ActivatedRules subscriptionId={confirm.data.subscription_id} />;
  const busy = preview.isPending || confirm.isPending;
  const sameMethod =
    review &&
    review.method.capability_id === method.capability_id &&
    review.method.capability_version === method.capability_version &&
    review.method.binding_version === method.binding_version;
  return (
    <section aria-label="Follow-up rules">
      <h3>Set up follow-up rules</h3>
      <form
        onSubmit={(event) => {
          event.preventDefault();
          if (!instruction.trim() || busy) return;
          pendingId.current ??= crypto.randomUUID();
          setReview(undefined);
          confirm.reset();
          preview.mutate(pendingId.current);
        }}
      >
        <label>
          When should this method follow up?
          <textarea
            value={instruction}
            maxLength={4000}
            required
            disabled={busy}
            onChange={(event) => {
              setInstruction(event.target.value);
              setReview(undefined);
              pendingId.current = null;
              preview.reset();
              confirm.reset();
            }}
          />
        </label>
        <button type="submit" disabled={!instruction.trim() || busy}>
          {preview.isPending ? "Preparing preview…" : "Preview follow-up rules"}
        </button>
      </form>
      {preview.isError && (
        <p role="alert">
          {preview.error instanceof ApiError && preview.error.status === 422
            ? preview.error.message
            : preview.error instanceof ApiError &&
                [403, 409, 410].includes(preview.error.status)
              ? "This preview is unavailable. Check your access and request a new preview."
              : "The preview could not be loaded. Try the same instruction again."}
        </p>
      )}
      {review && (
        <StaffCaseReview review={review}>
          {sameMethod ? (
            <button
              type="button"
              disabled={busy}
              onClick={() => confirm.mutate(review.token)}
            >
              {confirm.isPending ? "Activating…" : "Activate these rules"}
            </button>
          ) : (
            <p role="alert">
              The saved method version changed. Reopen the method and preview
              your instruction again.
            </p>
          )}
        </StaffCaseReview>
      )}
      {confirm.isError && (
        <p role="alert">
          {review
            ? "Activation could not be confirmed. Retry the same rules."
            : "This preview is no longer available. Check your access and preview the current rules again."}
        </p>
      )}
    </section>
  );
}
