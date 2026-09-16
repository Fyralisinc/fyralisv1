import { api } from "./data.js";
("use strict");
let company,
  recording,
  sources = {},
  selectedDay = "latest",
  entityTab = "knowledge",
  requestBusy = false,
  loadGeneration = 0;
const historyCache = new Map();
const $ = (id) => document.getElementById(id);
const node = (tag, cls, text) => {
  const n = document.createElement(tag);
  if (cls) n.className = cls;
  if (text !== undefined) n.textContent = text;
  return n;
};
const button = (label, cls, fn) => {
  const b = node("button", cls, label);
  b.type = "button";
  b.addEventListener("click", fn);
  return b;
};
const date = (s) =>
  new Date(s).toLocaleDateString("en-US", {
    month: "short",
    day: "numeric",
    timeZone: "UTC",
  });
const fullDate = (s) =>
  new Date(s).toLocaleDateString("en-US", {
    month: "long",
    day: "numeric",
    year: "numeric",
    timeZone: "UTC",
  });
const objects = () => company?.objects || [];
const object = (id) => objects().find((o) => o.id === id);
const byName = (name) => objects().find((o) => o.name === name);
const learned = () =>
  objects().flatMap((o) =>
    o.entries
      .filter((e) => e.mode === "synthesized")
      .map((e) => ({ ...e, owner: o })),
  );
const sourceTitle = (s) => s.content.split("\n")[0].replace(/^#+\s*/, "");
const excerpt = (s, n = 180) =>
  s.length > n ? s.slice(0, n).replace(/\s+\S*$/, "") + "…" : s;
const initials = (s) =>
  s
    .split(/[\s–]+/)
    .slice(0, 2)
    .map((p) => p[0])
    .join("");
const routes = [
  ["overview", "◈", "Overview"],
  ["projects", "▱", "Projects & systems"],
  ["people", "♧", "People"],
  ["insights", "✧", "Insights"],
  ["questions", "◌", "Open inquiries"],
  ["sources", "▤", "Sources"],
];
function go(route) {
  location.hash = route;
}
function notify(message) {
  $("toast").textContent = message;
  $("toast").hidden = false;
  setTimeout(() => ($("toast").hidden = true), 4500);
}

function openDialog(id) {
  if (!$(id).open) $(id).showModal();
}
for (const dialog of document.querySelectorAll("dialog")) {
  dialog
    .querySelector(".close")
    .addEventListener("click", () => dialog.close());
  dialog.addEventListener("click", (event) => {
    if (event.target === dialog) {
      const r = dialog.getBoundingClientRect();
      if (
        event.clientX < r.left ||
        event.clientX > r.right ||
        event.clientY < r.top ||
        event.clientY > r.bottom
      )
        dialog.close();
    }
  });
}
function sourceButton(id) {
  const s = sources[id];
  return button(
    s
      ? (s.channel ? `${s.channel} · ` : "") +
          (s.source_item_key === "people-directory"
            ? "People directory"
            : s.source_item_key)
      : "Source",
    "citation",
    () => showSource(id),
  );
}
function citations(ids) {
  const wrap = node("div", "citations");
  [...new Set(ids)].forEach((id) => wrap.append(sourceButton(id)));
  return wrap;
}
function showSource(id) {
  const s = sources[id];
  if (!s) return notify("That source is not available in this view.");
  $("source-title").textContent = sourceTitle(s);
  $("source-content").textContent = s.content;
  $("source-meta").textContent =
    `${fullDate(s.source_updated_at || s.source_created_at)} · Revision ${s.revision_key}`;
  $("source-channel").textContent = s.channel || "Recorded source";
  $("source-channel").className = "source-chip " + (s.channel || "");
  $("source-locator").textContent =
    typeof s.source_locator === "string" ? s.source_locator : "";
  openDialog("source-dialog");
}
function heading(title, subtitle, action) {
  const wrap = node("div", "page-heading");
  const text = node("div");
  text.append(node("h1", "", title), node("p", "muted", subtitle));
  wrap.append(text);
  if (action) wrap.append(action);
  return wrap;
}
function section(title, action) {
  const h = node("div", "section-heading");
  h.append(node("h2", "", title));
  if (action) h.append(action);
  return h;
}
function icon(o) {
  return node(
    "span",
    "object-icon",
    o.kind === "person" ? initials(o.name) : o.name[0],
  );
}
function objectCard(o) {
  const b = button(
    "",
    "object-card" + (o.kind === "person" ? " person-card" : ""),
    () => go("object/" + o.id),
  );
  const top = node("div", "object-card-top");
  const label = node("div");
  label.append(node("strong", "", o.name), node("span", "kind", o.kind));
  top.append(icon(o), label);
  b.append(top);
  const entry = o.entries.find((e) => e.mode === "observed") || o.entries[0];
  b.append(
    node(
      "p",
      "card-description",
      entry
        ? excerpt(entry.statement)
        : "No knowledge entry recorded in this snapshot.",
    ),
  );
  const foot = node("div", "card-foot");
  foot.append(
    node("span", "", `${o.entries.length} tracked questions`),
    node("span", "arrow", "Open →"),
  );
  b.append(foot);
  return b;
}
function entryCard(e, owner) {
  const card = node("details", "entry");
  const top = node("summary", "entry-top");
  top.append(node("span", "entry-question", e.question));
  card.append(top);
  const body = node("div", "entry-body");
  body.append(
    node(
      "span",
      "badge" + (e.mode === "synthesized" ? " learned" : ""),
      e.mode === "synthesized" ? "Learned finding" : "Observed",
    ),
    node("p", "entry-statement", e.statement),
    citations(e.sources),
  );
  const meta = node("div", "entry-meta");
  meta.append(
    node("span", "", `Recorded ${date(e.recorded_at)} · Revision ${e.version}`),
  );
  if (owner)
    meta.append(
      button(owner.name, "text-button", () => go("object/" + owner.id)),
    );
  body.append(meta);
  card.append(body);
  return card;
}
function latestObjects() {
  const priorities = [
    "Harbor",
    "Anchor",
    "Lens",
    "Loom",
    "Quarry",
    "Relay",
    "Cedar",
  ];
  return objects()
    .filter((o) => ["project", "system"].includes(o.kind))
    .sort((a, b) => {
      const pa = priorities.indexOf(a.name),
        pb = priorities.indexOf(b.name);
      return (
        (pa < 0 ? 99 : pa) - (pb < 0 ? 99 : pb) || a.name.localeCompare(b.name)
      );
    });
}
function overview() {
  const main = $("main");
  main.append(
    heading(
      "Rook Systems",
      "Projects, people and decisions · July–August 2026",
    ),
  );
  const projects = latestObjects().slice(0, 3);
  if (!projects.length) {
    main.append(
      node("p", "entity-empty", "No projects recorded at this date."),
    );
    return;
  }
  const requested = location.hash.split("/")[1],
    selected = projects.find((o) => o.id === requested) || projects[0];
  const choices = node("nav", "focus-projects");
  choices.setAttribute("aria-label", "Featured projects");
  for (const o of projects) {
    const b = button(
      o.name,
      "focus-project" + (o.id === selected.id ? " selected" : ""),
      () => go("overview/" + o.id),
    );
    b.setAttribute("aria-pressed", String(o.id === selected.id));
    choices.append(b);
  }
  main.append(choices);
  const focus = node("section", "focus-content");
  focus.append(
    section(
      selected.name,
      button("Open project →", "text-button", () =>
        go("object/" + selected.id),
      ),
    ),
  );
  selected.entries.slice(0, 3).forEach((e, i) => {
    const card = entryCard(e);
    card.open = i === 0;
    focus.append(card);
  });
  if (!selected.entries.length)
    focus.append(node("p", "muted", "No understanding recorded yet."));
  const actions = node("div", "focus-actions");
  actions.append(
    button("What changed?", "outline", () =>
      go("object/" + selected.id + "/history"),
    ),
    button("Connected people & projects", "outline", () =>
      go("object/" + selected.id + "/connections"),
    ),
    button("Ask about " + selected.name, "text-button", () =>
      openAsk("What should I know about " + selected.name + "?"),
    ),
  );
  focus.append(actions);
  main.append(focus);
  main.append(
    button("Browse all projects →", "text-button", () => go("projects")),
  );
}
function directory(kind) {
  const people = kind === "people";
  $("main").append(
    heading(
      people ? "People" : "Projects & systems",
      people
        ? "Understand roles, contributions and how they changed."
        : "Explore recorded work, dependencies and connected people.",
    ),
  );
  const tools = node("div", "directory-tools"),
    input = node("input", "filter-input");
  input.type = "search";
  input.placeholder = people ? "Find a person…" : "Find a project or system…";
  input.setAttribute("aria-label", input.placeholder);
  tools.append(input);
  const grid = node("div", "directory-grid");
  const list = people
    ? objects()
        .filter((o) => o.kind === "person")
        .sort((a, b) => a.name.localeCompare(b.name))
    : latestObjects();
  const render = () => {
    grid.replaceChildren();
    list
      .filter((o) =>
        (o.name + " " + o.entries.map((e) => e.statement).join(" "))
          .toLowerCase()
          .includes(input.value.toLowerCase()),
      )
      .forEach((o) => grid.append(objectCard(o)));
  };
  input.addEventListener("input", render);
  render();
  $("main").append(tools, grid);
}
function relatedTo(id) {
  const refs = new Map();
  for (const owner of objects())
    for (const e of owner.entries) {
      if (owner.id === id) {
        for (const linked of e.related)
          if (linked !== id && object(linked)) refs.set(linked, object(linked));
      } else if (e.related.includes(id)) refs.set(owner.id, owner);
    }
  return [...refs.values()].sort(
    (a, b) => a.kind.localeCompare(b.kind) || a.name.localeCompare(b.name),
  );
}
function relatedPanel(o) {
  const panel = node("section", "panel relations");
  panel.append(node("h3", "", "Connected in the record"));
  const related = relatedTo(o.id);
  for (const other of related.slice(0, 16)) {
    const row = button("", "related-row", () => go("object/" + other.id));
    const label = node("div");
    label.append(
      node("strong", "", other.name),
      node("span", "kind", other.kind),
    );
    row.append(icon(other), label);
    panel.append(row);
  }
  if (!related.length)
    panel.append(
      node(
        "p",
        "muted",
        "No grounded cross-object references in this snapshot.",
      ),
    );
  panel.append(
    node(
      "p",
      "micro",
      "Connections come from references in recorded knowledge. They do not imply ownership or causation.",
    ),
  );
  return panel;
}
async function historyFor(id) {
  if (!historyCache.has(id))
    historyCache.set(id, await api("/api/history/" + encodeURIComponent(id)));
  return historyCache.get(id);
}
async function entity(id, tab = "knowledge") {
  const o = object(id);
  if (!o) {
    $("main").append(
      heading(
        "Not recorded at this date",
        "Choose a later date or return to the company overview.",
      ),
    );
    return;
  }
  entityTab = tab;
  const title = node("div", "page-heading"),
    head = node("div", "entity-heading"),
    name = node("div");
  name.append(
    node("h1", "", o.name),
    node(
      "p",
      "muted",
      `${o.kind[0].toUpperCase() + o.kind.slice(1)} · ${o.entries.length} tracked questions`,
    ),
  );
  head.append(icon(o), name);
  title.append(
    head,
    button("✧ Ask about " + o.name, "outline", () =>
      openAsk(
        `What should I understand about ${o.name}, including current responsibilities, dependencies and unresolved questions?`,
      ),
    ),
  );
  $("main").append(title);
  const tabs = node("nav", "tabs");
  tabs.setAttribute("aria-label", "Entity sections");
  for (const [key, label] of [
    ["knowledge", "Understanding"],
    ["history", "What changed"],
    ["connections", "Connections"],
  ])
    tabs.append(
      button(label, "tab" + (tab === key ? " active" : ""), () =>
        go(`object/${id}/${key}`),
      ),
    );
  $("main").append(tabs);
  const layout = node("div", "entity-layout"),
    body = node("section"),
    aside = node("aside");
  aside.append(relatedPanel(o));
  const info = node("section", "panel");
  info.append(
    node("p", "eyebrow", "TRACEABLE UNDERSTANDING"),
    node(
      "p",
      "muted",
      "Open a source to inspect the original wording. Each question has its own revision history.",
    ),
    button("Find source records →", "text-button", () => {
      go("sources");
      setTimeout(() => {
        const input = $("source-filter");
        if (input) {
          input.value = o.name;
          input.dispatchEvent(new Event("input"));
        }
      }, 0);
    }),
  );
  aside.append(info);
  layout.append(body, aside);
  $("main").append(layout);
  if (tab === "knowledge") {
    o.entries.forEach((e) => body.append(entryCard(e)));
    if (!o.entries.length)
      body.append(
        node(
          "div",
          "entity-empty",
          "No knowledge entry was formed for this entity by the selected date.",
        ),
      );
  } else if (tab === "connections") {
    for (const other of objects())
      for (const e of other.entries) {
        if (
          (other.id === id && e.related.some((x) => x !== id)) ||
          (other.id !== id && e.related.includes(id))
        )
          body.append(entryCard(e, other));
      }
    if (!body.children.length)
      body.append(
        node(
          "div",
          "entity-empty",
          "No grounded references are recorded here.",
        ),
      );
  } else {
    body.append(node("div", "loading", "Loading persisted revisions…"));
    try {
      const h = await historyFor(id);
      if (!body.isConnected) return;
      body.replaceChildren();
      const events = h.history
        .filter((v) => new Date(v.recorded_at) <= new Date(company.cutoff))
        .reverse();
      for (const ev of events) {
        const item = node("section", "timeline-event");
        item.append(
          node(
            "p",
            "timeline-date",
            `${fullDate(ev.recorded_at)} · State revision ${ev.version}`,
          ),
        );
        for (const ch of ev.changes) {
          const e = ch.after || ch.before,
            change = node("div", "change");
          change.append(
            node(
              "span",
              "badge " + ch.kind,
              ch.kind === "added"
                ? "New understanding"
                : ch.kind === "revised"
                  ? "Revised"
                  : "Closed",
            ),
            node("h3", "", e.question),
          );
          if (ch.before && ch.after) {
            const old = node("details", "before");
            old.append(
              node("summary", "", "Previous wording"),
              node("p", "", ch.before.statement),
            );
            change.append(old);
          }
          change.append(
            node("p", ch.after ? "after" : "before", e.statement),
            citations(e.sources),
          );
          item.append(change);
        }
        body.append(item);
      }
      if (!events.length)
        body.append(
          node(
            "div",
            "entity-empty",
            "No publicly accessible revision history at this date.",
          ),
        );
    } catch (e) {
      body.replaceChildren(node("p", "muted", e.message));
    }
  }
}
function insights() {
  const list = learned();
  $("main").append(
    heading(
      "Learned understanding",
      "Patterns synthesized from evidence, with their limits preserved.",
    ),
  );
  if (!list.length)
    $("main").append(
      node(
        "div",
        "entity-empty",
        "No synthesized finding is recorded by the selected date.",
      ),
    );
  for (const e of list) $("main").append(entryCard(e, e.owner));
}
function inquiries() {
  $("main").append(
    heading(
      "Open inquiries",
      "Questions retained by the system; an open inquiry is not a proven claim.",
    ),
  );
  if (selectedDay !== "latest") {
    $("main").append(
      node(
        "div",
        "entity-empty",
        "Inquiry lifecycle is shown in the latest view only. Select Latest understanding to inspect it.",
      ),
    );
    return;
  }
  const list = company.inquiries.filter((q) => q.status === "open");
  const notice = node(
    "p",
    "historical-banner",
    "These are stored investigations. Some can lag newer source evidence; ask Fyralis to check a question against the latest record.",
  );
  $("main").append(notice);
  for (const q of list) {
    const card = node("article", "entry");
    card.append(
      node("span", "badge open", "Open inquiry"),
      node("h3", "", q.question),
      node("p", "entry-statement", q.why),
      node("p", "micro", "Needed: " + q.needed),
    );
    const tags = node("div", "link-tags");
    q.related.forEach((id) => {
      const o = object(id);
      if (o) tags.append(button(o.name, "link-tag", () => go("object/" + id)));
    });
    card.append(
      tags,
      button("Investigate this question ↗", "text-button", () =>
        openAsk(q.question),
      ),
    );
    $("main").append(card);
  }
  if (!list.length)
    $("main").append(
      node("div", "entity-empty", "No open public inquiry is recorded."),
    );
}
function sourceList() {
  $("main").append(
    heading(
      "Source library",
      "Original messages, transcripts, tickets and documents available at this date.",
    ),
  );
  const tools = node("div", "directory-tools"),
    input = node("input", "filter-input"),
    filter = node("select", "filter-input");
  input.id = "source-filter";
  input.type = "search";
  input.placeholder = "Find words in original sources…";
  input.setAttribute("aria-label", "Filter sources by text");
  filter.setAttribute("aria-label", "Source type");
  for (const type of ["all", "slack", "standup", "jira", "notion"]) {
    const option = node(
      "option",
      "",
      type === "all" ? "All sources" : type[0].toUpperCase() + type.slice(1),
    );
    option.value = type;
    filter.append(option);
  }
  tools.append(input, filter);
  const list = node("div", "source-list");
  function render() {
    list.replaceChildren();
    const rows = Object.values(company.sources)
      .filter(
        (s) =>
          (filter.value === "all" || s.channel === filter.value) &&
          (s.content + " " + s.source_item_key)
            .toLowerCase()
            .includes(input.value.toLowerCase()),
      )
      .sort((a, b) => new Date(b.recorded_at) - new Date(a.recorded_at));
    for (const s of rows) {
      const row = button("", "source-row", () => showSource(s.evidence_id)),
        content = node("div");
      content.append(
        node("strong", "", sourceTitle(s)),
        node("p", "", excerpt(s.content.replace(/\n/g, " "), 150)),
      );
      row.append(
        node("span", "source-chip " + s.channel, s.channel),
        content,
        node("time", "", date(s.source_updated_at || s.source_created_at)),
      );
      list.append(row);
    }
    if (!rows.length)
      list.append(node("p", "entity-empty", "No sources match this filter."));
  }
  input.addEventListener("input", render);
  filter.addEventListener("change", render);
  render();
  $("main").append(tools, list);
}
async function render() {
  if (!company) return;
  const [route = "overview", id, tab] = location.hash.slice(1).split("/");
  $("main").replaceChildren();
  const active =
    route === "object"
      ? object(id)?.kind === "person"
        ? "people"
        : "projects"
      : route;
  document
    .querySelectorAll(".nav-item")
    .forEach((b) => b.classList.toggle("active", b.dataset.route === active));
  const label =
    route === "object"
      ? object(id)?.name || "Entity"
      : routes.find((r) => r[0] === route)?.[2] || "Overview";
  $("breadcrumb").replaceChildren(
    document.createTextNode("Workspace"),
    node("span", "", "/"),
    document.createTextNode(label),
  );
  if (selectedDay !== "latest")
    $("main").append(
      node(
        "div",
        "historical-banner",
        `Recorded memory through ${fullDate(company.cutoff)}. Entity names use the current directory. Live questions use latest memory.`,
      ),
    );
  if (route === "projects" || route === "people") directory(route);
  else if (route === "object") await entity(id, tab);
  else if (route === "insights") insights();
  else if (route === "questions") inquiries();
  else if (route === "sources") sourceList();
  else overview();
}
async function loadDay(day) {
  const generation = ++loadGeneration;
  selectedDay = day;
  sessionStorage.setItem("rookDay", day);
  $("main").replaceChildren(
    node("div", "loading", "Reading recorded company memory…"),
  );
  try {
    const nextCompany = await api(
      "/api/company?day=" + encodeURIComponent(day),
    );
    if (generation !== loadGeneration) return;
    company = nextCompany;
    sources = { ...recording.sources, ...company.sources };
    $("time-note").textContent =
      day === "latest"
        ? "Source-backed, with history preserved"
        : `Historical snapshot · ${company.counts.sources} sources`;
    $("custom-day").value = day === "latest" ? "" : day;
    $("day").value = [...$("day").options].some((o) => o.value === day)
      ? day
      : "";
    await render();
  } catch (e) {
    $("main").replaceChildren(node("p", "entity-empty", e.message));
  }
}
$("day").addEventListener("change", () => loadDay($("day").value));
$("custom-day").addEventListener("change", () => {
  if ($("custom-day").value) loadDay($("custom-day").value);
});
function openSearch() {
  openDialog("search-dialog");
  $("search-input").focus();
  searchResults();
}
function searchResults() {
  const term = $("search-input").value.toLowerCase().trim(),
    target = $("search-results");
  target.replaceChildren();
  for (const o of objects()
    .filter((o) => o.name.toLowerCase().includes(term))
    .slice(0, 8)) {
    const b = button("", "search-hit", () => {
      $("search-dialog").close();
      go("object/" + o.id);
    });
    b.append(
      node("span", "", o.name),
      node("small", "", `${o.kind} · ${o.entries.length} knowledge entries`),
    );
    target.append(b);
  }
  if (term.length > 1) {
    for (const s of Object.values(company.sources)
      .filter((s) => s.content.toLowerCase().includes(term))
      .slice(0, 7)) {
      const b = button("", "search-hit", () => {
        $("search-dialog").close();
        showSource(s.evidence_id);
      });
      b.append(
        node("span", "", excerpt(sourceTitle(s), 90)),
        node("small", "", `${s.channel} · ${date(s.source_updated_at)}`),
      );
      target.append(b);
    }
  }
  if (!target.children.length)
    target.append(
      node("p", "muted", "No matches in this snapshot. Try a different term."),
    );
}
$("command").addEventListener("click", openSearch);
$("search-input").addEventListener("input", searchResults);
document.addEventListener("keydown", (event) => {
  if ((event.metaKey || event.ctrlKey) && event.key.toLowerCase() === "k") {
    event.preventDefault();
    openSearch();
  }
});
function openAsk(question) {
  if (question) $("ask-input").value = question;
  openDialog("ask-dialog");
  if (!requestBusy) $("ask-input").focus();
}
$("ask-top").addEventListener("click", () => openAsk());
function answerBlocks(answer, parent) {
  for (const s of answer.segments) {
    const block = node("section", "answer-segment");
    block.append(
      node("p", "", s.text),
      citations(s.citations.map((c) => c.evidence_id)),
    );
    parent.append(block);
  }
}
function busy(value) {
  requestBusy = value;
  $("ask-submit").disabled = value || !recording.live_enabled;
  $("ask-input").disabled = value;
}
async function poll(id) {
  try {
    const job = await api("/api/questions/" + encodeURIComponent(id));
    if (job.status === "running") {
      setTimeout(() => poll(id), 1500);
      return;
    }
    sessionStorage.removeItem("rookQuestion");
    busy(false);
    if (job.status === "failed") throw Error(job.error);
    sources = { ...sources, ...job.result.sources };
    $("ask-results").replaceChildren(
      node("p", "eyebrow", "LIVE ANSWER"),
      node("h3", "", job.question),
    );
    answerBlocks(job.result, $("ask-results"));
    $("ask-results").append(node("p", "micro", job.result.coverage));
    $("ask-status").textContent =
      `Answer ready · ${job.result.searches} additional search rounds`;
  } catch (e) {
    sessionStorage.removeItem("rookQuestion");
    busy(false);
    $("ask-status").textContent = e.message;
  }
}
$("ask-form").addEventListener("submit", async (event) => {
  event.preventDefault();
  const question = $("ask-input").value.trim();
  if (!question || requestBusy || !recording.live_enabled) return;
  busy(true);
  $("ask-status").textContent =
    "Reading company memory and searching sources as needed…";
  try {
    const id = crypto.randomUUID();
    await api("/api/questions", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ id, question }),
    });
    sessionStorage.setItem("rookQuestion", id);
    poll(id);
  } catch (e) {
    busy(false);
    $("ask-status").textContent = e.message;
  }
});
function openStory(index = 0) {
  const c = recording.cases[index];
  sources = { ...sources, ...recording.sources };
  $("story-tabs").replaceChildren();
  recording.cases
    .slice(0, 4)
    .forEach((item, i) =>
      $("story-tabs").append(
        button(`${i + 1}. ${item.label}`, i === index ? "active" : "", () =>
          openStory(i),
        ),
      ),
    );
  $("story-title").textContent = c.title;
  $("story-question").textContent = c.question;
  $("story-answer").replaceChildren();
  answerBlocks(c, $("story-answer"));
  if (index === 1)
    $("story-answer").append(
      node(
        "p",
        "micro",
        "Review note: the activation claim could use a more direct citation.",
      ),
    );
  openDialog("story-dialog");
}
$("tour-button").addEventListener("click", () => openStory(0));
$("story-open").addEventListener("click", async () => {
  $("story-dialog").close();
  if (selectedDay !== "latest") await loadDay("latest");
  const harbor = byName("Harbor");
  if (harbor) go("object/" + harbor.id);
});
window.addEventListener("hashchange", render);
(async () => {
  try {
    recording = await api("/api/demo");
    for (const [route, glyph, label] of routes) {
      const b = button("", "nav-item", () => go(route));
      b.dataset.route = route;
      b.title = label;
      b.setAttribute("aria-label", label);
      b.append(
        node("span", "nav-icon", glyph),
        node("span", "nav-title", label),
      );
      $("navigation").append(b);
    }
    busy(false);
    $("live-note").textContent = recording.live_enabled
      ? "Uses the live model. Questions may take a minute."
      : "Live questions are not enabled on this server.";
    await loadDay(sessionStorage.getItem("rookDay") || "latest");
    const active = sessionStorage.getItem("rookQuestion");
    if (active && recording.live_enabled) {
      busy(true);
      $("ask-status").textContent = "Reconnecting to your question…";
      poll(active);
    }
  } catch (e) {
    $("main").replaceChildren(
      node(
        "div",
        "entity-empty",
        "Unable to open company memory: " + e.message,
      ),
    );
  }
})();
