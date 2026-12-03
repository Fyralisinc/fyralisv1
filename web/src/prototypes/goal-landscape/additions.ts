import { z } from "zod";

export const additionsPrefix = "fyralis:goal-landscape:local-additions:v1:";
const text = z
  .string()
  .refine(
    (value) => Boolean(value.trim()),
    "Describe the addition before saving.",
  );
const kind = z.enum(["requirement", "goal", "action"]);
const relation = z.enum(["required", "helpful"]);
const attachment = z
  .object({
    condition_id: text,
    assessment_id: text.nullable(),
    goal_version_id: text.nullable().default(null),
    label: text,
  })
  .nullable();
const wording = z.object({
  text,
  kind,
  relation,
  linked_goal_id: z.string().nullable(),
});
export const additionSchema = wording.extend({
  id: text,
  goal_id: text,
  goal_version_id: text,
  parent_item_id: z.string().nullable(),
  attachment,
  archived: z.boolean(),
  history: z.array(wording.extend({ at: text })),
});
export const additionDraftSchema = z.object({
  id: text,
  text: z.string(),
  kind,
  relation,
  linked_goal_id: z.string().nullable(),
  parent_item_id: z.string().nullable(),
  attachment,
  editing_id: z.string().nullable(),
  step: z.enum(["write", "review"]),
});
const documentSchema = z
  .object({
    version: z.literal(1),
    revision: z.number().int().nonnegative(),
    tenant: text,
    person: text,
    entries: z.array(additionSchema),
    drafts: z.record(z.string(), additionDraftSchema),
  })
  .superRefine((doc, context) => {
    if (
      new Set(doc.entries.map((entry) => entry.id)).size !== doc.entries.length
    )
      context.addIssue({
        code: "custom",
        message: "An addition appears more than once.",
      });
    for (const entry of doc.entries) {
      const visited = new Set([entry.id]);
      let parent = entry.parent_item_id;
      while (parent) {
        if (visited.has(parent)) {
          context.addIssue({
            code: "custom",
            message: "An addition cannot contain itself.",
          });
          break;
        }
        visited.add(parent);
        const record = doc.entries.find((item) => item.id === parent);
        if (!record || record.goal_id !== entry.goal_id) {
          context.addIssue({
            code: "custom",
            message: "The supporting item is no longer available in this goal.",
          });
          break;
        }
        parent = record.parent_item_id;
      }
    }
    const edges = new Map<string, string[]>();
    for (const entry of doc.entries)
      if (!entry.archived && entry.kind === "goal" && entry.linked_goal_id)
        edges.set(entry.goal_id, [
          ...(edges.get(entry.goal_id) ?? []),
          entry.linked_goal_id,
        ]);
    const visit = (id: string, path: Set<string>): boolean => {
      if (path.has(id)) return false;
      const next = new Set([...path, id]);
      return (edges.get(id) ?? []).every((child) => visit(child, next));
    };
    if ([...edges.keys()].some((id) => !visit(id, new Set())))
      context.addIssue({
        code: "custom",
        message:
          "That link creates a loop between preview goals. Choose another goal or a new draft.",
      });
  });

const writableDocumentSchema = documentSchema.superRefine((doc, context) => {
  for (const entry of doc.entries) {
    const parent = doc.entries.find((item) => item.id === entry.parent_item_id);
    if (
      !entry.archived &&
      parent &&
      (parent.kind === "action" ||
        (parent.kind === "goal" && parent.linked_goal_id))
    )
      context.addIssue({
        code: "custom",
        message:
          "Change the parent back to a requirement or local goal draft before restoring or attaching this item.",
      });
  }
});

export type LocalAddition = z.infer<typeof additionSchema>;
export type AdditionDraft = z.infer<typeof additionDraftSchema>;
export type AdditionDocument = z.infer<typeof documentSchema>;
export type AdditionScope = { tenant: string; person: string };
export class AdditionConflict extends Error {}

export function additionsKey(scope: AdditionScope) {
  return (
    additionsPrefix +
    encodeURIComponent(scope.tenant) +
    ":" +
    encodeURIComponent(scope.person)
  );
}
export function emptyAdditions(scope: AdditionScope): AdditionDocument {
  return { version: 1, revision: 0, ...scope, entries: [], drafts: {} };
}
export function readAdditions(scope: AdditionScope) {
  try {
    const raw = localStorage.getItem(additionsKey(scope));
    const data = raw
      ? documentSchema.parse(JSON.parse(raw))
      : emptyAdditions(scope);
    if (data.tenant !== scope.tenant || data.person !== scope.person)
      throw new Error("Scope mismatch");
    return { data, error: "", blocked: false };
  } catch {
    return {
      data: emptyAdditions(scope),
      error:
        "Saved additions could not be read. Existing browser data was left untouched. Retry before saving.",
      blocked: true,
    };
  }
}
export function writeAdditions(scope: AdditionScope, doc: AdditionDocument) {
  const parsed = writableDocumentSchema.parse(doc);
  if (parsed.tenant !== scope.tenant || parsed.person !== scope.person)
    throw new Error("This preview cannot save another viewer’s additions.");
  const current = localStorage.getItem(additionsKey(scope));
  const revision = current
    ? documentSchema.parse(JSON.parse(current)).revision
    : 0;
  if (revision !== parsed.revision)
    throw new AdditionConflict(
      "Additions changed in another tab. Retry saved additions before saving; your text is kept.",
    );
  const saved = { ...parsed, revision: revision + 1 };
  localStorage.setItem(additionsKey(scope), JSON.stringify(saved));
  return saved;
}
export function newAdditionDraft(
  parent_item_id: string | null = null,
  context: AdditionDraft["attachment"] = null,
): AdditionDraft {
  return {
    id: crypto.randomUUID(),
    text: "",
    kind: "requirement",
    relation: "helpful",
    linked_goal_id: null,
    parent_item_id,
    attachment: context,
    editing_id: null,
    step: "write",
  };
}
export function editAdditionDraft(entry: LocalAddition): AdditionDraft {
  return {
    id: entry.id,
    text: entry.text,
    kind: entry.kind,
    relation: entry.relation,
    linked_goal_id: entry.linked_goal_id,
    parent_item_id: entry.parent_item_id,
    attachment: entry.attachment,
    editing_id: entry.id,
    step: "write",
  };
}
export function commitAddition(
  doc: AdditionDocument,
  draft: AdditionDraft,
  goal: { goal_id: string; version_id: string },
  draftKey = goal.goal_id,
) {
  const previous = doc.entries.find((entry) => entry.id === draft.id);
  if (previous && !draft.editing_id)
    throw new AdditionConflict(
      "That draft was already saved. Retry saved additions to keep newer wording as a separate draft.",
    );
  if (
    draft.editing_id &&
    (!previous ||
      previous.id !== draft.editing_id ||
      previous.goal_id !== goal.goal_id)
  )
    throw new AdditionConflict(
      "The original addition is unavailable. Your wording is kept; retry saved additions before editing it.",
    );
  const item = additionSchema.parse({
    ...draft,
    goal_id: goal.goal_id,
    goal_version_id: goal.version_id,
    relation: draft.kind === "requirement" ? "required" : draft.relation,
    linked_goal_id: draft.kind === "goal" ? draft.linked_goal_id : null,
    archived: previous?.archived ?? false,
    history: previous
      ? [
          ...previous.history,
          {
            text: previous.text,
            kind: previous.kind,
            relation: previous.relation,
            linked_goal_id: previous.linked_goal_id,
            at: new Date().toISOString(),
          },
        ]
      : [],
  });
  const drafts = { ...doc.drafts };
  if (drafts[draftKey]?.id === draft.id) delete drafts[draftKey];
  return writableDocumentSchema.parse({
    ...doc,
    entries: [...doc.entries.filter((entry) => entry.id !== item.id), item],
    drafts,
  });
}
export function additionError(error: unknown) {
  if (error instanceof z.ZodError)
    return error.issues[0]?.message ?? "Review the addition and try again.";
  if (error instanceof AdditionConflict) return error.message;
  return "Could not save in this browser. Your text is still here. Try again or copy it before leaving.";
}
