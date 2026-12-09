import { useEffect, useLayoutEffect, useRef, useState } from "react";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { currentSessionVersion } from "../api/client";
import {
  operationApi,
  pendingOperation,
  sendOperation,
  type OperationRequest,
  type Terms,
} from "../api/capabilityRequests";
import "../design/capability-requests.css";
import { WorkReceipt } from "./WorkReceipt";
import { useGoalDraft } from "./GoalDrafts";
import { WorkspaceSetupHelp } from "./WorkspaceSetupHelp";
import {
  PreparationFields,
  type PreparationFeedback,
} from "./PreparationFields";
export interface PreparedRequest {
  request: number;
  goalId: string;
  title: string;
  outcome: string;
  specification: string;
}
const label = (value: string) => value.replaceAll("_", " ");
const localTime = (value: string) => new Date(value).toLocaleString();
const iso = (value: FormDataEntryValue | null) =>
  new Date(String(value)).toISOString();
const value = (form: FormData, key: string) =>
  String(form.get(key) ?? "").trim();
const lines = (text: string) =>
  text
    .split("\n")
    .map((x) => x.trim())
    .filter(Boolean);
type FormWriting = Record<
  string,
  {
    fields: Record<string, string[]>;
    labels: Record<string, string>;
    lastField?: string;
  }
>;
const formValues = (form: HTMLFormElement) => {
  const values: Record<string, string[]> = {};
  for (const field of form.querySelectorAll<
    HTMLInputElement | HTMLTextAreaElement | HTMLSelectElement
  >("[name]")) {
    values[field.name] ??= [];
    if (field instanceof HTMLSelectElement)
      values[field.name].push(
        ...[...field.selectedOptions].map((option) => option.value),
      );
    else if (
      !(field instanceof HTMLInputElement) ||
      !["checkbox", "radio"].includes(field.type) ||
      field.checked
    )
      values[field.name].push(field.value);
  }
  return values;
};
const restoreFields = (
  form: HTMLFormElement,
  valuesByName: Record<string, string[]>,
  reveal = false,
) => {
  let last: HTMLElement | undefined;
  for (const field of form.querySelectorAll<
    HTMLInputElement | HTMLTextAreaElement | HTMLSelectElement
  >("[name]")) {
    const values = valuesByName[field.name];
    if (!values) continue;
    if (field instanceof HTMLSelectElement)
      for (const option of field.options)
        option.selected = values.includes(option.value);
    else if (
      field instanceof HTMLInputElement &&
      ["checkbox", "radio"].includes(field.type)
    )
      field.checked = values.includes(field.value);
    else field.value = values[0] ?? "";
    if (reveal)
      for (
        let parent = field.parentElement;
        parent;
        parent = parent.parentElement
      )
        if (parent instanceof HTMLDetailsElement) parent.open = true;
    last = field;
  }
  return last;
};
function Field({
  name,
  title,
  type = "text",
  initial,
  required = true,
}: {
  name: string;
  title: string;
  type?: string;
  initial?: string;
  required?: boolean;
}) {
  return (
    <label>
      {title}
      <input
        name={name}
        type={type}
        defaultValue={initial}
        required={required}
        step={type === "number" ? "any" : undefined}
      />
    </label>
  );
}
export function CapabilityRequests({
  providers,
  actor,
  onUnsavedChange,
  prepared,
  onPreparedHandled,
  onOpenGoal,
  openRequest,
  onOpenRequestHandled,
  resumeWritingRequest,
}: {
  providers: { object_id: string; name: string }[];
  actor: string;
  onUnsavedChange?: (unsaved: boolean) => void;
  prepared?: PreparedRequest;
  onPreparedHandled?: () => void;
  onOpenGoal?: (id: string) => void;
  openRequest?: { providerId: string; requestId: string; request: number };
  onOpenRequestHandled?: (request: number) => void;
  resumeWritingRequest?: number;
}) {
  const client = useQueryClient();
  const [forms, setForms, , formsUnsaved] = useGoalDraft<FormWriting>(
    `request-writing:${actor}`,
    {},
    (value) => Object.keys(value).length > 0,
    (value) => ({
      title: "Delivery request writing",
      resume: "request",
      content: Object.values(value)
        .flatMap((form) =>
          Object.entries(form.fields).map(
            ([name, values]) =>
              `${form.labels[name] ?? name}: ${values.join("\n")}`,
          ),
        )
        .join("\n\n"),
    }),
  );
  const [provider, setProvider] = useGoalDraft(
    `requests:${actor}:provider`,
    providers[0]?.object_id ?? "",
  );
  const [selected, setSelected] = useGoalDraft<string | undefined>(
    `requests:${actor}:selected`,
    undefined,
  );
  const [creating, setCreating] = useGoalDraft(
    `requests:${actor}:creating`,
    false,
  );
  const [preparationDraft, setPreparationDraft, , preparationUnsaved] =
    useGoalDraft(
      `request-inputs:${actor}:${selected ?? ""}`,
      "",
      (value) => Boolean(value.trim()),
      (value) => ({
        title: "Delivery request inputs",
        content: value,
        resume: "request",
      }),
    );
  const unsaved = formsUnsaved || preparationUnsaved;
  const [pendingNavigation, setPendingNavigation] = useState<() => void>();
  const workspace = useRef<HTMLElement>(null);
  const lastEdited = useRef<HTMLElement | null>(null);
  const formBaselines = useRef(new WeakMap<HTMLFormElement, string>());
  const snapshot = (form: HTMLFormElement) => JSON.stringify(formValues(form));
  const formKey = (form: HTMLFormElement) =>
    `${provider}:${creating ? "new" : selected}:${form.dataset.requestForm}`;
  const rememberForm = (event: React.FocusEvent<HTMLElement>) => {
    const form = (event.target as HTMLElement).closest("form");
    if (form?.dataset.requestForm && !formBaselines.current.has(form))
      formBaselines.current.set(form, snapshot(form));
  };
  const trackWriting = (event: React.FormEvent<HTMLElement>) => {
    const form = (event.target as HTMLElement).closest("form");
    if (!form?.dataset.requestForm) return;
    lastEdited.current = event.target as HTMLElement;
    const current = formValues(form);
    const baseline = JSON.parse(
      formBaselines.current.get(form) ?? "{}",
    ) as Record<string, string[]>;
    const fields = Object.fromEntries(
      Object.entries(current).filter(
        ([name, values]) =>
          JSON.stringify(values) !== JSON.stringify(baseline[name] ?? []),
      ),
    );
    const labels = Object.fromEntries(
      [
        ...form.querySelectorAll<
          HTMLInputElement | HTMLTextAreaElement | HTMLSelectElement
        >("[name]"),
      ].map((field) => [
        field.name,
        field.labels?.[0]?.textContent?.trim() ?? field.name,
      ]),
    );
    setForms((saved) => {
      const next = { ...saved };
      delete next[formKey(form)];
      if (Object.keys(fields).length)
        next[formKey(form)] = {
          fields,
          labels,
          lastField: (event.target as HTMLInputElement).name,
        };
      return next;
    });
  };
  const navigate = (change: () => void) => {
    if (unsaved) setPendingNavigation(() => change);
    else change();
  };
  useEffect(() => {
    onUnsavedChange?.(unsaved);
    return () => onUnsavedChange?.(false);
  }, [unsaved, onUnsavedChange]);
  useEffect(() => {
    if (!unsaved) setPendingNavigation(undefined);
  }, [unsaved]);
  useEffect(() => {
    if (!unsaved) return;
    const protect = (event: BeforeUnloadEvent) => {
      event.preventDefault();
      event.returnValue = "";
    };
    window.addEventListener("beforeunload", protect);
    return () => window.removeEventListener("beforeunload", protect);
  }, [unsaved]);
  const [preparedBasis, setPreparedBasis] = useGoalDraft<
    PreparedRequest | undefined
  >(`requests:${actor}:prepared`, undefined);
  const [preparedRequestId, setPreparedRequestId] = useGoalDraft<
    string | undefined
  >(`requests:${actor}:prepared-id`, undefined);
  const [requestReview, setRequestReview] = useGoalDraft<Terms | undefined>(
    `requests:${actor}:review`,
    undefined,
  );
  const createForm = useRef<HTMLFormElement>(null);
  const requestReviewRef = useRef<HTMLElement>(null);
  const preparedFocus = useRef<number | undefined>(undefined);
  const createdArrival = useRef<string | undefined>(undefined);
  const detailTitle = useRef<HTMLHeadingElement>(null);
  useEffect(() => {
    if (!prepared) return;
    navigate(() => {
      setPreparedBasis(prepared);
      setRequestReview(undefined);
      setCreating(true);
      setSelected(undefined);
      setSource(undefined);
      setHistory(undefined);
      onPreparedHandled?.();
    });
  }, [prepared?.request]);
  const [error, setError] = useState("");
  const [savedMessage, setSavedMessage] = useState("");
  const [workFeedback, setWorkFeedback] = useGoalDraft<
    | {
        requestId: string;
        purpose: string;
        feedback: PreparationFeedback;
      }
    | undefined
  >(`requests:${actor}:feedback`, undefined);
  const [exceptionAction, setExceptionAction] = useState("");
  const [busy, setBusy] = useState(false);
  const [pending, setPending] = useState(() => pendingOperation(actor));
  const records = useQuery({
    queryKey: ["operations", actor, provider],
    queryFn: () => operationApi.list(provider),
    enabled: !!provider,
  });
  const catalog = useQuery({
    queryKey: ["capabilityChoices", actor, provider],
    queryFn: () => operationApi.catalog(provider),
    enabled: !!provider,
  });
  const detail = useQuery({
    queryKey: ["operation", actor, selected],
    queryFn: () => operationApi.detail(selected!),
    enabled: !!selected,
  });
  const pendingPath = pending?.path.match(
    /^\/capability-requests\/([^/]+)\/([^/?]+)$/,
  );
  const pendingRequestId = pendingPath?.[1];
  const pendingTerms = pending?.body.terms as Partial<Terms> | undefined;
  const pendingProvider =
    pending?.path === "/capability-requests" &&
    typeof pendingTerms?.provider_object_id === "string"
      ? pendingTerms.provider_object_id
      : undefined;
  const pendingRead = useQuery({
    queryKey: ["operation", actor, pendingRequestId],
    queryFn: () => operationApi.detail(pendingRequestId!),
    enabled: Boolean(pendingRequestId),
    staleTime: 0,
    refetchOnMount: "always",
  });
  const pendingProviderRead = useQuery({
    queryKey: ["operations", actor, pendingProvider],
    queryFn: () => operationApi.list(pendingProvider!),
    enabled: Boolean(pendingProvider),
    staleTime: 0,
    refetchOnMount: "always",
  });
  const pendingContext = pendingRead.data;
  const pendingAction =
    pendingPath?.[2] === "commands"
      ? String(pending?.body.action)
      : pendingPath?.[2];
  const pendingRoles = pendingContext?.roles ?? [];
  // Native answer replay reauthorizes this exact principal-bound command before
  // checking a current question, which the original accepted answer may remove.
  const pendingRoleAllowed =
    pendingAction === "note"
      ? pendingRoles.length > 0
      : pendingAction === "answer"
        ? pendingPath?.[2] === "answer" &&
          typeof pending?.body.command_id === "string" &&
          Boolean(pending.body.command_id)
        : ["assess", "commit", "learn", "work-learn", "fail"].includes(
              pendingAction ?? "",
            )
          ? pendingRoles.includes("plan")
          : ["start", "report"].includes(pendingAction ?? "")
            ? pendingRoles.includes("execute")
            : ["accept", "reject"].includes(pendingAction ?? "")
              ? pendingRoles.includes("accept")
              : pendingAction === "work"
                ? pending?.body.purpose === "gap"
                  ? pendingRoles.includes("plan")
                  : pending?.body.purpose === "fulfillment" &&
                    pendingRoles.includes("execute")
                : pendingAction === "revise"
                  ? pendingRoles.includes("request") &&
                    pendingContext?.request.requester_object_id === actor
                  : pendingAction === "cancel"
                    ? pendingRoles.includes("plan") ||
                      (pendingRoles.includes("request") &&
                        pendingContext?.request.requester_object_id === actor)
                    : false;
  const canRetryPending =
    !records.isError &&
    (pendingRequestId
      ? pendingRead.isSuccess &&
        !pendingRead.isFetching &&
        pendingContext?.actor_object_id === actor &&
        pendingContext.request.request_id === pendingRequestId &&
        pendingRoleAllowed
      : Boolean(
          pendingProvider &&
          pendingProviderRead.isSuccess &&
          !pendingProviderRead.isFetching &&
          pendingProviderRead.data?.actor_object_id === actor &&
          pendingProviderRead.data.roles.includes("request"),
        ));
  const recordsData = records.isError ? undefined : records.data;
  const catalogData = catalog.isError ? undefined : catalog.data;
  const detailData =
    detail.isError || records.isError ? undefined : detail.data;
  const previousForms = useRef<FormWriting>({});
  useLayoutEffect(() => {
    const liveForms =
      workspace.current?.querySelectorAll<HTMLFormElement>(
        "form[data-request-form]",
      ) ?? [];
    for (const form of liveForms) {
      const key = formKey(form);
      const removed = previousForms.current[key];
      const baseline = formBaselines.current.get(form);
      if (removed && !forms[key] && baseline) {
        const original = JSON.parse(baseline) as Record<string, string[]>;
        restoreFields(
          form,
          Object.fromEntries(
            Object.keys(removed.fields).map((name) => [
              name,
              original[name] ?? [],
            ]),
          ),
        );
        if (form.dataset.requestForm === "exception") setExceptionAction("");
      }
    }
    previousForms.current = forms;
    if (creating && requestReview && !forms[`${provider}:new:create`])
      setRequestReview(undefined);
    if (records.isFetching || catalog.isFetching || detail.isFetching) return;
    for (const form of liveForms) {
      if (formBaselines.current.has(form)) continue;
      formBaselines.current.set(form, snapshot(form));
      const kept = forms[formKey(form)];
      if (!kept) continue;
      lastEdited.current = restoreFields(form, kept.fields, true) ?? null;
      if (form.dataset.requestForm === "exception")
        setExceptionAction(kept.fields.action?.[0] ?? "");
    }
  });
  const handledOpen = useRef<number | undefined>(undefined);
  const openingRequest = useRef<string | undefined>(undefined);
  const [readRetry, setReadRetry] = useState(0);
  const resumeRequest = `${resumeWritingRequest ?? 0}:${readRetry}`;
  const handledResume = useRef<string | undefined>(undefined);
  const resumeIntent = useRef<
    { request: string; cancelled: boolean; completed: boolean } | undefined
  >(undefined);
  const [resumeReady, setResumeReady] = useState<string>();
  const resumeScope = `${actor}:${provider}:${selected ?? ""}:${creating}:${currentSessionVersion()}`;
  useEffect(() => {
    if (
      (!resumeWritingRequest && !readRetry) ||
      handledResume.current === resumeRequest
    )
      return;
    handledResume.current = resumeRequest;
    const intent = {
      request: resumeRequest,
      cancelled: false,
      completed: false,
    };
    resumeIntent.current = intent;
    const moved = () => {
      intent.cancelled = true;
    };
    window.addEventListener("pointerdown", moved, true);
    window.addEventListener("keydown", moved, true);
    const providerRead = client.fetchQuery({
      queryKey: ["operations", actor, provider],
      queryFn: () => operationApi.list(provider),
      staleTime: 0,
    });
    const catalogRead = client.fetchQuery({
      queryKey: ["capabilityChoices", actor, provider],
      queryFn: () => operationApi.catalog(provider),
      staleTime: 0,
    });
    const currentRead =
      selected && !creating
        ? client
            .fetchQuery({
              queryKey: ["operation", actor, selected],
              queryFn: () => operationApi.detail(selected),
              staleTime: 0,
            })
            .then(
              (result) =>
                result.actor_object_id === actor &&
                result.request.request_id === selected &&
                result.request.terms.provider_object_id === provider,
            )
        : Promise.resolve(true);
    void Promise.allSettled([providerRead, currentRead, catalogRead]).then(
      ([context, matches, catalogResult]) => {
        if (
          !intent.cancelled &&
          context.status === "fulfilled" &&
          context.value.actor_object_id === actor &&
          matches.status === "fulfilled" &&
          matches.value &&
          (!creating || catalogResult.status === "fulfilled")
        )
          setResumeReady(intent.request);
      },
    );
    return () => {
      intent.cancelled = true;
      window.removeEventListener("pointerdown", moved, true);
      window.removeEventListener("keydown", moved, true);
    };
  }, [resumeRequest, resumeScope]);
  useEffect(() => {
    const intent = resumeIntent.current;
    if (
      !intent ||
      intent.request !== resumeReady ||
      intent.cancelled ||
      intent.completed ||
      records.isFetching ||
      catalog.isFetching ||
      detail.isFetching ||
      records.isError ||
      (!creating && detail.isError)
    )
      return;
    const frame = requestAnimationFrame(() => {
      const section = workspace.current;
      if (
        !section?.isConnected ||
        section.closest(".workspace-hidden") ||
        intent.cancelled ||
        document.activeElement?.closest('[role="dialog"]')
      )
        return;
      const prefix = `${provider}:${creating ? "new" : selected}:`;
      const key = Object.keys(forms)
        .reverse()
        .find((name) => name.startsWith(prefix));
      const kept = key ? forms[key] : undefined;
      const form = [
        ...section.querySelectorAll<HTMLFormElement>("form[data-request-form]"),
      ].find((candidate) => key === formKey(candidate));
      const fields = form
        ? [
            ...form.querySelectorAll<
              HTMLInputElement | HTMLTextAreaElement | HTMLSelectElement
            >("[name]"),
          ]
        : [];
      const available = (field: HTMLElement) =>
        !field.matches(":disabled") &&
        !field.closest("[hidden], [inert], .workspace-hidden");
      const target =
        fields.find(
          (field) => field.name === kept?.lastField && available(field),
        ) ??
        fields.find((field) => kept?.fields[field.name] && available(field)) ??
        (preparationDraft
          ? section.querySelector<HTMLElement>(
              '[aria-label="Work inputs"] input:not(:disabled), [aria-label="Work inputs"] textarea:not(:disabled), [aria-label="Work inputs"] select:not(:disabled)',
            )
          : null) ??
        (creating ? requestReviewRef.current : null) ??
        detailTitle.current;
      if (!target) return;
      for (
        let parent = target.parentElement;
        parent && parent !== section;
        parent = parent.parentElement
      )
        if (parent instanceof HTMLDetailsElement) parent.open = true;
      intent.completed = true;
      target.focus({ preventScroll: true });
      target.scrollIntoView?.({ block: "center", behavior: "auto" });
    });
    return () => cancelAnimationFrame(frame);
  }, [
    resumeReady,
    resumeScope,
    records.isFetching,
    catalog.isFetching,
    detail.isFetching,
    records.isError,
    detail.isError,
    forms,
    preparationDraft,
  ]);
  useEffect(() => {
    if (!openRequest || handledOpen.current === openRequest.request) return;
    handledOpen.current = openRequest.request;
    onOpenRequestHandled?.(openRequest.request);
    navigate(() => {
      setProvider(openRequest.providerId);
      setSelected(openRequest.requestId);
      setCreating(false);
      setSource(undefined);
      setHistory(undefined);
      openingRequest.current = openRequest.requestId;
      void client.invalidateQueries({
        queryKey: ["operation", actor, openRequest.requestId],
      });
    });
  }, [openRequest?.request]);
  const reading = useRef({ identity: "", epoch: 0 });
  const readIdentity = `${actor}:${provider}:${selected ?? ""}:${currentSessionVersion()}:${Boolean(records.isError || detail.isError)}`;
  if (reading.current.identity !== readIdentity)
    reading.current = {
      identity: readIdentity,
      epoch: reading.current.epoch + 1,
    };
  const mounted = useRef(true);
  const sourceSequence = useRef(0);
  const historySequence = useRef(0);
  useEffect(() => {
    mounted.current = true;
    return () => {
      mounted.current = false;
      sourceSequence.current++;
      historySequence.current++;
    };
  }, []);
  const [source, setSource] = useState<{
    epoch: number;
    content: string;
    source_locator: string;
    recorded_at: string;
  }>();
  const [history, setHistory] = useState<{
    epoch: number;
    items: OperationRequest[];
  }>();
  const readSource = async (
    load: () => ReturnType<typeof operationApi.source>,
  ) => {
    const epoch = reading.current.epoch;
    const sequence = ++sourceSequence.current;
    const current = () =>
      mounted.current &&
      epoch === reading.current.epoch &&
      sequence === sourceSequence.current;
    try {
      const result = await load();
      if (current()) {
        setSource({ ...result, epoch });
        setError("");
      }
    } catch (problem) {
      if (current()) {
        setSource(undefined);
        setError((problem as Error).message);
      }
    }
  };
  const readHistory = async (id: string) => {
    const epoch = reading.current.epoch;
    const sequence = ++historySequence.current;
    const current = () =>
      mounted.current &&
      epoch === reading.current.epoch &&
      sequence === historySequence.current;
    try {
      const result = await operationApi.history(id);
      if (current()) {
        setHistory({ items: result.items, epoch });
        setError("");
      }
    } catch (problem) {
      if (current()) {
        setHistory(undefined);
        setError((problem as Error).message);
      }
    }
  };
  const refresh = async () => {
    await Promise.all([
      client.invalidateQueries({ queryKey: ["operations", actor] }),
      client.invalidateQueries({ queryKey: ["operation", actor] }),
      client.invalidateQueries({ queryKey: ["capabilityChoices", actor] }),
    ]);
  };
  const submit = async (
    path: string,
    body: Record<string, unknown>,
    retry = false,
  ) => {
    if (retry && !canRetryPending) return false;
    setBusy(true);
    setError("");
    setSavedMessage("");
    try {
      const result = await sendOperation(actor, { path, body }, retry);
      setSelected(result.request.request_id);
      if (path === "/capability-requests") {
        createdArrival.current = result.request.request_id;
        setPreparedRequestId(
          preparedBasis ? result.request.request_id : undefined,
        );
        setRequestReview(undefined);
      }
      setCreating(false);
      await refresh();
      if (result.preparation) {
        setWorkFeedback({
          requestId: result.request.request_id,
          purpose: String(body.purpose),
          feedback: result.preparation,
        });
        return false;
      }
      setWorkFeedback(undefined);
      setSavedMessage(
        body.action === "revise"
          ? "Revised terms saved."
          : body.action === "note"
            ? "Your information is saved with its attribution and source reference."
            : body.action === "cancel"
              ? "Request cancelled. The record and its reason are preserved."
              : body.action === "accept"
                ? "This delivery is accepted. Your acceptance is recorded below."
                : result.work
                  ? "Work started. Its progress is recorded below."
                  : path === "/capability-requests"
                    ? "Request created. No delivery commitment has been made yet."
                    : "Saved to this request.",
      );
      return true;
    } catch (e) {
      setError(
        e instanceof Error
          ? e.message
          : "The command could not be completed. Reload the request before correcting it.",
      );
      return false;
    } finally {
      setBusy(false);
      setPending(pendingOperation(actor));
    }
  };
  const command = (action: string, payload: Record<string, unknown> = {}) =>
    selected && detailData
      ? submit(`/capability-requests/${selected}/commands`, {
          command_id: crypto.randomUUID(),
          expected_version: detailData.request.version,
          action,
          ...payload,
        })
      : Promise.resolve(false);
  const review = (action: string, payload: Record<string, unknown> = {}) =>
    selected && detailData
      ? submit(`/capability-requests/${selected}/${action}`, {
          command_id: crypto.randomUUID(),
          expected_version: detailData.request.version,
          ...payload,
        })
      : Promise.resolve(false);
  const terms = (form: FormData): Terms => {
    const chosen = catalogData?.items.find(
      (c) => c.record.capability_id === value(form, "capability"),
    )?.record;
    if (!chosen) throw new Error("Choose an available capability.");
    return {
      capability: {
        capability_id: chosen.capability_id,
        version: chosen.version,
      },
      provider_object_id: provider,
      outcome: value(form, "outcome"),
      quantity: value(form, "quantity"),
      unit: value(form, "unit"),
      destination: value(form, "destination"),
      specification: value(form, "specification"),
      deliver_by: value(form, "deliver_by")
        ? iso(form.get("deliver_by"))
        : null,
      acceptance_criteria: lines(value(form, "criteria")),
    };
  };
  const onForm = async (
    event: React.FormEvent<HTMLFormElement>,
    run: (form: FormData) => Promise<boolean> | undefined,
  ) => {
    event.preventDefault();
    const form = event.currentTarget;
    const submitter = (event.nativeEvent as SubmitEvent).submitter;
    const submitted = new FormData(form);
    const submittedSnapshot = snapshot(form);
    const submittedKey = formKey(form);
    try {
      if (await run(submitted)) {
        if (snapshot(form) === submittedSnapshot) {
          formBaselines.current.set(form, submittedSnapshot);
          setForms((saved) => {
            const next = { ...saved };
            delete next[submittedKey];
            return next;
          });
        }
      }
    } catch (e) {
      setError((e as Error).message);
    } finally {
      requestAnimationFrame(() => {
        if (
          document.activeElement === document.body &&
          submitter?.isConnected &&
          !submitter.closest("[hidden], [inert], .workspace-hidden")
        )
          submitter.focus();
      });
    }
  };
  const r = detailData?.request;
  const lastRequest = useRef<{ id: string; version: number } | undefined>(
    undefined,
  );
  useEffect(() => {
    if (!r) return;
    if (
      lastRequest.current &&
      (lastRequest.current.id !== r.request_id ||
        lastRequest.current.version !== r.version)
    )
      setExceptionAction("");
    lastRequest.current = { id: r.request_id, version: r.version };
  }, [r?.request_id, r?.version]);
  const roles = detailData?.roles ?? recordsData?.roles ?? [];
  const hasRequestRole =
    !records.isError && Boolean(recordsData?.roles.includes("request"));
  const canCreateRequest = !records.isFetching && hasRequestRole;
  useEffect(() => {
    if (requestReview && hasRequestRole) requestReviewRef.current?.focus();
  }, [requestReview, hasRequestRole]);
  useEffect(() => {
    if (
      !creating ||
      !preparedBasis ||
      !hasRequestRole ||
      requestReview ||
      preparedFocus.current === preparedBasis.request
    )
      return;
    const frame = requestAnimationFrame(() => {
      createForm.current
        ?.querySelector<HTMLSelectElement>('[name="capability"]')
        ?.focus();
      preparedFocus.current = preparedBasis.request;
    });
    return () => cancelAnimationFrame(frame);
  }, [creating, preparedBasis?.request, hasRequestRole]);
  const terminal = r && ["fulfilled", "failed", "cancelled"].includes(r.status);
  const names = detailData?.names ?? {};
  useEffect(() => {
    if (
      createdArrival.current !== r?.request_id ||
      detail.isFetching ||
      detail.isError ||
      !detailTitle.current ||
      detailTitle.current.closest("[hidden], [inert], .workspace-hidden")
    )
      return;
    detailTitle.current.focus();
    createdArrival.current = undefined;
  });
  useEffect(() => {
    if (
      openingRequest.current !== r?.request_id ||
      detail.isFetching ||
      !detailData
    )
      return;
    const target =
      workspace.current?.querySelector<HTMLElement>(
        'textarea[name="answer"]',
      ) ?? detailTitle.current;
    target?.focus({ preventScroll: true });
    openingRequest.current = undefined;
  });
  return (
    <main
      ref={workspace}
      className="capability-workspace"
      onFocusCapture={rememberForm}
      onChangeCapture={trackWriting}
    >
      <header>
        <div>
          <h1>Delivery requests</h1>
          <p>Agree on what will be delivered and how you’ll accept it.</p>
        </div>
        <label>
          Provider
          <select
            aria-label="Provider"
            value={provider}
            disabled={busy}
            onChange={(e) => {
              const next = e.target.value;
              navigate(() => {
                setProvider(next);
                setSelected(undefined);
                setCreating(false);
              });
            }}
          >
            {providers.map((p) => (
              <option key={p.object_id} value={p.object_id}>
                {p.name}
              </option>
            ))}
          </select>
        </label>
      </header>
      {pendingNavigation && (
        <aside className="request-unsaved" role="alert">
          <p>You have unsaved changes to this request.</p>
          <button
            onClick={() => {
              setPendingNavigation(undefined);
              if (lastEdited.current?.isConnected) lastEdited.current.focus();
            }}
          >
            Keep editing
          </button>
          <button
            onClick={() => {
              formBaselines.current = new WeakMap();
              setForms({});
              setPreparationDraft("");
              setPendingNavigation(undefined);
              pendingNavigation();
            }}
          >
            Discard changes and switch
          </button>
        </aside>
      )}
      {recordsData && (
        <p>
          Signed in as {recordsData.actor_name} ·{" "}
          {roles.map(label).join(", ") || "read access"}
        </p>
      )}
      {error && (
        <p role="alert" className="local-error">
          {error}{" "}
          <button onClick={() => void refresh()}>Reload current records</button>
        </p>
      )}
      {savedMessage && (
        <p className="request-saved" role="status">
          {savedMessage}
        </p>
      )}
      {pending && (
        <aside role="status">
          <strong>A command is awaiting confirmation.</strong>
          <p>
            Retry sends the same saved command. It cannot create a second
            commitment or repeat a completed review.
          </p>
          {!canRetryPending && (
            <p>
              This command is kept. Current request access is required to retry.
              <button
                disabled={
                  busy ||
                  pendingRead.isFetching ||
                  pendingProviderRead.isFetching
                }
                onClick={() => void refresh()}
              >
                Recheck request access
              </button>
            </p>
          )}
          <button
            disabled={busy || !canRetryPending}
            onClick={() => void submit(pending.path, pending.body, true)}
          >
            Retry saved command
          </button>
        </aside>
      )}
      {(records.isError ||
        catalog.isError ||
        detail.isError ||
        pendingRead.isError ||
        pendingProviderRead.isError) && (
        <p role="alert">
          Records could not be loaded.{" "}
          <button
            onClick={() => {
              setReadRetry((value) => value + 1);
              void refresh();
            }}
          >
            Retry loading
          </button>
        </p>
      )}
      <div className="operation-layout">
        <aside>
          <button
            disabled={!canCreateRequest || busy || !!pending}
            onClick={() => {
              if (creating) return;
              navigate(() => {
                setCreating(true);
                setPreparedBasis(undefined);
                setRequestReview(undefined);
                setSelected(undefined);
                setSource(undefined);
                setHistory(undefined);
              });
            }}
          >
            New request
          </button>
          {records.isFetching && <p>Loading requests…</p>}
          {recordsData?.items.length === 0 && <p>No requests yet.</p>}
          {recordsData?.items.map((item) => (
            <button
              className={selected === item.request_id ? "selected" : ""}
              key={item.request_id}
              disabled={busy}
              onClick={() => {
                if (selected === item.request_id && !creating) return;
                navigate(() => {
                  setSelected(item.request_id);
                  setCreating(false);
                  setSource(undefined);
                  setHistory(undefined);
                });
              }}
            >
              <strong>{item.terms.outcome}</strong>
              <small>
                {item.terms.quantity} {item.terms.unit} · {label(item.status)}
              </small>
            </button>
          ))}
        </aside>
        <section aria-label="Request details" aria-busy={busy}>
          <fieldset
            key={`${actor}:${provider}:${creating ? "new" : (selected ?? "")}`}
            className="request-editing-scope"
            disabled={
              busy ||
              records.isFetching ||
              catalog.isFetching ||
              (!creating && detail.isFetching)
            }
            aria-label="Current work request"
          >
            {preparedBasis &&
              (creating || r?.request_id === preparedRequestId) && (
                <aside className="request-goal-context">
                  <p>
                    Prepared from <strong>{preparedBasis.title}</strong>
                  </p>
                  {onOpenGoal && (
                    <button
                      type="button"
                      onClick={() => onOpenGoal(preparedBasis.goalId)}
                    >
                      Return to goal
                    </button>
                  )}
                </aside>
              )}
            {creating && !hasRequestRole && (
              <div role="status">
                <p>
                  {records.isFetching
                    ? "Checking request access…"
                    : "Creating a request requires request permission. Your prepared context is kept here."}
                </p>
                {!records.isFetching && (
                  <button type="button" onClick={() => void refresh()}>
                    Check access again
                  </button>
                )}
              </div>
            )}
            {creating && (
              <form
                data-request-form="create"
                ref={createForm}
                hidden={!hasRequestRole}
                inert={!hasRequestRole}
                onInvalidCapture={(event) => {
                  const details = (event.target as HTMLElement).closest(
                    "details",
                  );
                  if (details) details.open = true;
                }}
                onSubmit={(event) => {
                  if (!canCreateRequest) {
                    event.preventDefault();
                    return;
                  }
                  if (!requestReview) {
                    event.preventDefault();
                    try {
                      setRequestReview(
                        terms(new FormData(event.currentTarget)),
                      );
                    } catch (problem) {
                      setError((problem as Error).message);
                    }
                  } else
                    void onForm(event, () =>
                      submit("/capability-requests", {
                        command_id: crypto.randomUUID(),
                        terms: requestReview,
                      }),
                    );
                }}
              >
                <h2>Define a request</h2>
                <div
                  hidden={Boolean(requestReview)}
                  inert={Boolean(requestReview)}
                >
                  <TermsFields
                    key={preparedBasis?.request ?? "new"}
                    choices={catalogData?.items ?? []}
                    initial={
                      preparedBasis
                        ? {
                            outcome: preparedBasis.outcome,
                            specification: preparedBasis.specification,
                          }
                        : undefined
                    }
                    compact
                  />
                </div>
                {requestReview && (
                  <section
                    className="request-review"
                    aria-label="Review work request"
                    ref={requestReviewRef}
                    tabIndex={-1}
                  >
                    <h3>{requestReview.outcome}</h3>
                    <p>
                      {requestReview.quantity} {requestReview.unit} ·{" "}
                      {providers.find(
                        (p) => p.object_id === requestReview.provider_object_id,
                      )?.name ?? "Selected provider"}
                    </p>
                    <p>
                      <strong>Deliver to:</strong> {requestReview.destination}
                    </p>
                    <p>{requestReview.specification}</p>
                    <ul>
                      {requestReview.acceptance_criteria.map(
                        (criterion, index) => (
                          <li key={index}>{criterion}</li>
                        ),
                      )}
                    </ul>
                    <p>
                      {requestReview.deliver_by
                        ? `Requested deadline: ${localTime(requestReview.deliver_by)}`
                        : "No deadline agreed yet."}
                    </p>
                    <p>
                      Creating a request asks for this work. The provider has
                      not committed to deliver it yet.
                    </p>
                    <button
                      type="button"
                      disabled={busy || !!pending}
                      onClick={() => {
                        setRequestReview(undefined);
                        requestAnimationFrame(() =>
                          createForm.current
                            ?.querySelector<HTMLInputElement>(
                              '[name="outcome"]',
                            )
                            ?.focus(),
                        );
                      }}
                    >
                      Edit request
                    </button>
                  </section>
                )}
                <button disabled={busy || !!pending || !canCreateRequest}>
                  {requestReview ? "Create request" : "Review request"}
                </button>
              </form>
            )}
            {!creating && !r && (
              <p role={selected ? "status" : undefined}>
                {selected && detail.isPending
                  ? "Opening the saved request…"
                  : selected && detail.isError
                    ? "The saved request could not be loaded. Try opening it again."
                    : "Select a request or create one from the company’s evidenced capabilities."}
              </p>
            )}
            {!creating && r && detailData && (
              <>
                <h2 ref={detailTitle} tabIndex={-1}>
                  {r.terms.outcome}
                </h2>
                <p>
                  <strong>{label(r.status)}</strong> · revision {r.version}
                </p>
                <p>
                  {r.terms.quantity} {r.terms.unit} · {r.terms.specification} ·{" "}
                  {r.terms.destination}
                </p>
                <p>
                  Requested by{" "}
                  {names[r.requester_object_id] ?? "authorized requester"}; due{" "}
                  {r.terms.deliver_by
                    ? localTime(r.terms.deliver_by)
                    : "Unknown — human confirmation required before commitment"}
                  .
                </p>
                <ul>
                  {r.terms.acceptance_criteria.map((c) => (
                    <li key={c}>{c}</li>
                  ))}
                </ul>
                {r.last_reason && <p>{r.last_reason}</p>}
                <ReviewCard title="Feasibility" review={r.assessment} />
                {r.assessment?.human_question && (
                  <aside>
                    <h3>
                      Question for{" "}
                      {names[r.assessment.human_question.recipient_object_id] ??
                        "the named person"}
                    </h3>
                    <p>{r.assessment.human_question.question}</p>
                    <p>{r.assessment.human_question.routing_reason}</p>
                    {actor ===
                      r.assessment.human_question.recipient_object_id &&
                      !terminal && (
                        <form
                          data-request-form="answer"
                          onSubmit={(e) =>
                            onForm(e, (f) =>
                              review("answer", {
                                response_text: value(f, "answer"),
                              }),
                            )
                          }
                        >
                          <label>
                            Your answer or transcription
                            <textarea
                              name="answer"
                              required
                              maxLength={20000}
                            />
                          </label>
                          <button disabled={busy || !!pending}>
                            Submit answer and reassess
                          </button>
                        </form>
                      )}
                  </aside>
                )}
                {!terminal &&
                  roles.includes("plan") &&
                  !["in_progress", "awaiting_acceptance"].includes(
                    r.status,
                  ) && (
                    <button
                      disabled={busy || !!pending}
                      onClick={() => void review("assess")}
                    >
                      Assess current request
                    </button>
                  )}
                {!terminal &&
                  !r.commitment &&
                  roles.includes("request") &&
                  r.requester_object_id === actor && (
                    <details>
                      <summary>Revise request terms</summary>
                      <form
                        data-request-form="revise"
                        onSubmit={(e) =>
                          onForm(e, (f) =>
                            command("revise", { terms: terms(f) }),
                          )
                        }
                      >
                        <TermsFields
                          initial={r.terms}
                          choices={catalogData?.items ?? []}
                        />
                        <button disabled={busy || !!pending}>
                          Save revised terms
                        </button>
                      </form>
                    </details>
                  )}
                {!terminal &&
                  roles.includes("plan") &&
                  ["ready", "needs_reconfirmation", "committed"].includes(
                    r.status,
                  ) &&
                  r.assessment && (
                    <details open>
                      <summary>Commit to delivery</summary>
                      <form
                        data-request-form="commit"
                        onSubmit={(e) =>
                          onForm(e, (f) =>
                            command("commit", {
                              commitment: {
                                assessment_run_id:
                                  r.assessment!.learning_run_id,
                                capability: r.assessment!.assessment.capability,
                                promised_by: iso(f.get("promised")),
                                reservation_reference: value(f, "reservation"),
                                inventory_evidence_ids: f.getAll("inventory"),
                                resources: [
                                  {
                                    resource_object_id: value(f, "resource"),
                                    starts_at: iso(f.get("start")),
                                    ends_at: iso(f.get("end")),
                                  },
                                ],
                              },
                            }),
                          )
                        }
                      >
                        <p>
                          Confirm the real stock reservation and exclusive
                          resource booking. Fyralis checks overlapping declared
                          bookings; the planner checks stock sufficiency.
                        </p>
                        <Field
                          name="reservation"
                          title="Stock / scheduling reservation reference"
                        />
                        <Field
                          name="promised"
                          title="Promised delivery by (your local time)"
                          type="datetime-local"
                        />
                        <label>
                          Inventory evidence
                          <select name="inventory" multiple required>
                            {detailData.sources.map((s) => (
                              <option key={s.evidence_id} value={s.evidence_id}>
                                {s.label}
                              </option>
                            ))}
                          </select>
                        </label>
                        <label>
                          Exclusive resource
                          <select name="resource" required>
                            <option value="">Choose resource</option>
                            {detailData.resources.map((x) => (
                              <option key={x.object_id} value={x.object_id}>
                                {x.name}
                              </option>
                            ))}
                          </select>
                        </label>
                        <Field
                          name="start"
                          title="Booking starts (your local time)"
                          type="datetime-local"
                        />
                        <Field
                          name="end"
                          title="Booking ends (your local time)"
                          type="datetime-local"
                        />
                        <button disabled={busy || !!pending}>
                          Confirm human commitment
                        </button>
                      </form>
                    </details>
                  )}
                {r.commitment && (
                  <p>
                    Committed by{" "}
                    {names[r.commitment.actor_object_id] ??
                      "authorized planner"}{" "}
                    · promised {localTime(r.commitment.promised_by)} ·{" "}
                    {r.commitment.reservation_reference}
                  </p>
                )}
                {r.status === "committed" && roles.includes("execute") && (
                  <button
                    disabled={busy || !!pending}
                    onClick={() => void command("start")}
                  >
                    Record work started
                  </button>
                )}
                {!terminal && detailData.work_available && (
                  <section aria-label="Request execution">
                    {workFeedback?.requestId === r.request_id && (
                      <PreparationFields
                        feedback={workFeedback.feedback}
                        draft={preparationDraft || '{"inputFields":{}}'}
                        onDraft={setPreparationDraft}
                        disabled={busy || !!pending}
                        onSubmit={(values) => {
                          const sent = preparationDraft;
                          void review("work", {
                            purpose: workFeedback.purpose,
                            values,
                          }).then((saved) => {
                            if (saved)
                              setPreparationDraft((current) =>
                                current === sent ? "" : current,
                              );
                          });
                        }}
                      />
                    )}
                    {r.status === "needs_information" &&
                      roles.includes("plan") && (
                        <button
                          disabled={busy || !!pending}
                          onClick={() =>
                            void review("work", { purpose: "gap" })
                          }
                        >
                          Gather the missing information
                        </button>
                      )}
                    {r.status === "in_progress" &&
                      roles.includes("execute") && (
                        <button
                          disabled={busy || !!pending}
                          onClick={() =>
                            void review("work", { purpose: "fulfillment" })
                          }
                        >
                          Execute the committed request
                        </button>
                      )}
                    <button onClick={() => void refresh()}>
                      Refresh work and answers
                    </button>
                  </section>
                )}
                {detailData.work?.map((work) => (
                  <div key={work.request.command_id}>
                    <WorkReceipt initial={work} />
                    {work.inputs
                      .filter((i) => i.kind === "evidence")
                      .map((i, index) => (
                        <button
                          key={i.reference}
                          onClick={() => {
                            void readSource(() =>
                              operationApi.workSource(
                                r.request_id,
                                work.request.command_id,
                                i.reference,
                              ),
                            );
                          }}
                        >
                          Read captured original {index + 1}
                        </button>
                      ))}
                    {!terminal &&
                      roles.includes("plan") &&
                      work.inputs.some((i) => i.kind === "evidence") && (
                        <form
                          data-request-form={`work-learn:${work.request.command_id}`}
                          onSubmit={(e) =>
                            onForm(e, (f) =>
                              review("work-learn", {
                                work_id: work.request.command_id,
                                evidence_id: value(f, "work_evidence"),
                              }),
                            )
                          }
                        >
                          <label>
                            Original answer to learn from
                            <select name="work_evidence" required>
                              <option value="">Select captured evidence</option>
                              {work.inputs
                                .filter((i) => i.kind === "evidence")
                                .map((i, index) => (
                                  <option key={i.reference} value={i.reference}>
                                    Captured original {index + 1}
                                  </option>
                                ))}
                            </select>
                          </label>
                          <button disabled={busy || !!pending}>
                            Learn and reassess this request
                          </button>
                        </form>
                      )}
                  </div>
                ))}
                {r.report && (
                  <article>
                    <h3>Latest reported delivery</h3>
                    <p>
                      {r.report.quantity} {r.report.unit} · observed{" "}
                      {localTime(r.report.observed_at)} ·{" "}
                      {names[r.report.actor_object_id] ?? "authorized operator"}
                    </p>
                    <p>{r.report.note}</p>
                    <p>
                      {r.report.completed
                        ? "Completion reported; acceptance is separate."
                        : "Partial progress reported."}
                    </p>
                  </article>
                )}
                {["in_progress", "awaiting_acceptance"].includes(r.status) &&
                  roles.includes("execute") && (
                    <form
                      data-request-form="report"
                      onSubmit={(e) =>
                        onForm(e, (f) =>
                          command("report", {
                            report: {
                              quantity: value(f, "quantity"),
                              unit: r.terms.unit,
                              observed_at: iso(f.get("observed")),
                              completed: f.has("completed"),
                              note: value(f, "report"),
                              ...(f.has("correct")
                                ? {
                                    corrects_evidence_id: r.report?.evidence_id,
                                  }
                                : {}),
                            },
                          }),
                        )
                      }
                    >
                      <h3>Report cumulative delivery</h3>
                      <Field
                        name="quantity"
                        title={`Total delivered (${r.terms.unit})`}
                        type="number"
                      />
                      <Field
                        name="observed"
                        title="Observed at (your local time)"
                        type="datetime-local"
                      />
                      <label>
                        What happened / paper or voice reference
                        <textarea name="report" required maxLength={2000} />
                      </label>
                      <label>
                        <input name="completed" type="checkbox" /> Completion
                        reported
                      </label>
                      {r.report && (
                        <label>
                          <input name="correct" type="checkbox" /> Correct the
                          latest report; preserve its history
                        </label>
                      )}
                      <button disabled={busy || !!pending}>
                        Save delivery report
                      </button>
                    </form>
                  )}
                {r.status === "awaiting_acceptance" &&
                  roles.includes("accept") &&
                  r.report && (
                    <form
                      data-request-form="accept"
                      onSubmit={(e) =>
                        onForm(e, (f) =>
                          command("accept", {
                            acceptance: {
                              report_evidence_id: r.report!.evidence_id,
                              confirmed_criteria: f.getAll("criterion"),
                              destination_confirmed: f.has("destination"),
                              specification_confirmed: f.has("specification"),
                              note: value(f, "acceptance"),
                            },
                          }),
                        )
                      }
                    >
                      <h3>Accept the result</h3>
                      {r.terms.acceptance_criteria.map((c) => (
                        <label key={c}>
                          <input
                            name="criterion"
                            value={c}
                            type="checkbox"
                            required
                          />
                          {c}
                        </label>
                      ))}
                      <label>
                        <input name="destination" type="checkbox" required />{" "}
                        Correct destination
                      </label>
                      <label>
                        <input name="specification" type="checkbox" required />{" "}
                        Agreed specification met
                      </label>
                      <Field name="acceptance" title="Acceptance note" />
                      <button disabled={busy || !!pending}>
                        Accept this exact delivery report
                      </button>
                    </form>
                  )}
                {r.acceptance && (
                  <p>
                    Accepted by{" "}
                    {names[r.acceptance.actor_object_id] ??
                      "authorized acceptor"}
                    : {r.acceptance.note}
                  </p>
                )}
                {!terminal &&
                  (roles.includes("plan") ||
                    (r.status === "awaiting_acceptance" &&
                      roles.includes("accept")) ||
                    (!r.commitment && r.requester_object_id === actor)) && (
                    <form
                      data-request-form="exception"
                      onSubmit={(e) =>
                        onForm(e, (f) =>
                          command(value(f, "action"), {
                            reason: value(f, "reason"),
                          }),
                        )
                      }
                    >
                      <h3>Exception or withdrawal</h3>
                      <label>
                        Action
                        <select
                          name="action"
                          required
                          value={exceptionAction}
                          onChange={(event) =>
                            setExceptionAction(event.target.value)
                          }
                        >
                          <option value="">Choose action</option>
                          {r.status === "awaiting_acceptance" &&
                            roles.includes("accept") && (
                              <option value="reject">
                                Reject completion / request rework
                              </option>
                            )}
                          {roles.includes("plan") && (
                            <option value="fail">Record failure</option>
                          )}
                          {(roles.includes("plan") ||
                            (!r.commitment &&
                              r.requester_object_id === actor)) && (
                            <option value="cancel">Cancel request</option>
                          )}
                        </select>
                      </label>
                      <Field name="reason" title="Reason" />
                      <button disabled={busy || !!pending || !exceptionAction}>
                        {exceptionAction === "cancel"
                          ? "Cancel request"
                          : exceptionAction === "reject"
                            ? "Request rework"
                            : exceptionAction === "fail"
                              ? "Record failure"
                              : "Choose an action"}
                      </button>
                    </form>
                  )}
                {roles.length > 0 && (
                  <details>
                    <summary>Add information from a person or record</summary>
                    <form
                      data-request-form="note"
                      onSubmit={(e) =>
                        onForm(e, (f) =>
                          command("note", {
                            note: {
                              text: value(f, "text"),
                              reference: value(f, "reference"),
                              observed_at: iso(f.get("observed")),
                            },
                          }),
                        )
                      }
                    >
                      <label>
                        Attributed information
                        <textarea name="text" required maxLength={2000} />
                      </label>
                      <Field
                        name="reference"
                        title="Person / paper / voice recording reference"
                      />
                      <Field
                        name="observed"
                        title="Observed at (your local time)"
                        type="datetime-local"
                      />
                      <button disabled={busy || !!pending}>
                        Save attributed information
                      </button>
                    </form>
                  </details>
                )}
                {roles.includes("plan") && (
                  <form
                    data-request-form="learn"
                    onSubmit={(e) =>
                      onForm(e, (f) =>
                        review("learn", { evidence_id: value(f, "evidence") }),
                      )
                    }
                  >
                    <h3>Learn and reassess</h3>
                    <p>
                      Select this request’s saved note, delivery or acceptance
                      report. Learning keeps attributed reports separate from
                      independently verified performance.
                    </p>
                    <label>
                      Original evidence
                      <select name="evidence" required>
                        <option value="">Choose a source</option>
                        {detailData.sources
                          .filter((s) => r.evidence_ids.includes(s.evidence_id))
                          .map((s) => (
                            <option key={s.evidence_id} value={s.evidence_id}>
                              {s.label}
                            </option>
                          ))}
                      </select>
                    </label>
                    <button disabled={busy || !!pending}>
                      Ingest evidence and reassess
                    </button>
                  </form>
                )}
                <ReviewCard title="Outcome learning" review={r.feedback} />
                <details>
                  <summary>Original evidence and history</summary>
                  {detailData.sources.map((s) => (
                    <button
                      key={s.evidence_id}
                      onClick={() =>
                        void readSource(() =>
                          operationApi.source(r.request_id, s.evidence_id),
                        )
                      }
                    >
                      {s.label}
                    </button>
                  ))}
                  <button onClick={() => void readHistory(r.request_id)}>
                    Read version history
                  </button>
                  {detailData && history?.epoch === reading.current.epoch && (
                    <ol>
                      {history.items.map((h) => (
                        <li key={h.version}>
                          Revision {h.version}: {label(h.status)}
                          {h.report
                            ? ` · ${h.report.quantity} ${h.report.unit}`
                            : ""}
                        </li>
                      ))}
                    </ol>
                  )}
                </details>
              </>
            )}
            {detailData && source?.epoch === reading.current.epoch && (
              <article className="operation-source">
                <h3>Original source</h3>
                <p>
                  {source.source_locator} · recorded{" "}
                  {localTime(source.recorded_at)}
                </p>
                <pre>{source.content}</pre>
                <button
                  onClick={() => {
                    sourceSequence.current++;
                    setSource(undefined);
                  }}
                >
                  Close source
                </button>
              </article>
            )}
          </fieldset>
        </section>
      </div>
    </main>
  );
}
function ReviewCard({
  title,
  review,
}: {
  title: string;
  review: OperationRequest["assessment"];
}) {
  return review ? (
    <article>
      <h3>
        {title}: {label(review.assessment.status)}
      </h3>
      <p>{review.assessment.summary}</p>
      {review.assessment.missing_conditions.length > 0 && (
        <ul>
          {review.assessment.missing_conditions.map((c) => (
            <li key={c}>{c}</li>
          ))}
        </ul>
      )}
    </article>
  ) : null;
}
function TermsFields({
  choices,
  initial,
  compact = false,
}: {
  choices: {
    record: {
      capability_id: string;
      status: string;
      definition: { name: string };
    };
    needs_review: boolean;
  }[];
  initial?: Partial<Terms>;
  compact?: boolean;
}) {
  return (
    <>
      <label>
        Capability
        <select
          name="capability"
          required
          defaultValue={initial?.capability?.capability_id}
        >
          <option value="">Choose capability</option>
          {choices
            .filter((c) => c.record.status === "active")
            .map((c) => (
              <option
                key={c.record.capability_id}
                value={c.record.capability_id}
              >
                {c.record.definition.name}
                {c.needs_review ? " (needs review)" : ""}
              </option>
            ))}
        </select>
      </label>
      {choices.length === 0 && <WorkspaceSetupHelp need="capabilities" />}
      <Field
        name="outcome"
        title="Requested outcome"
        initial={initial?.outcome}
      />
      <details
        className="request-delivery-details"
        open={!compact || undefined}
      >
        <summary>Delivery details</summary>
        <Field
          name="quantity"
          title="Quantity"
          type="number"
          initial={initial?.quantity}
        />
        <Field name="unit" title="Exact unit" initial={initial?.unit} />
        <Field
          name="destination"
          title="Destination"
          initial={initial?.destination}
        />
        <label>
          Specification
          <textarea
            name="specification"
            required
            defaultValue={initial?.specification}
          />
        </label>
        <Field
          name="deliver_by"
          title="Delivery deadline (your local time; leave blank if unknown)"
          type="datetime-local"
          required={false}
          initial={
            initial?.deliver_by
              ? new Date(
                  new Date(initial.deliver_by).getTime() -
                    new Date(initial.deliver_by).getTimezoneOffset() * 60000,
                )
                  .toISOString()
                  .slice(0, 16)
              : undefined
          }
        />
      </details>
      <label>
        Acceptance criteria (one per line)
        <textarea
          name="criteria"
          required
          defaultValue={initial?.acceptance_criteria?.join("\n")}
        />
      </label>
    </>
  );
}
