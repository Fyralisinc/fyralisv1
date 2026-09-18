# GitHub code graph and retrieval in Fyralis

- Date: 2026-09-18
- Audience: engineering and product leads
- Scope: the GitHub code-intelligence path only
- Status: describes the implemented local/company-test path and the intended production lifecycle;
  it does not claim that deferred graph levels or production workers already exist

## Executive summary

Fyralis maintains the code graph primarily so it can retrieve the right code, from the right
repository and exact revision, when Think needs implementation context. It is also useful for
incremental indexing, access control, provenance and explaining why a chunk was selected. It is
not the company's canonical State, and code changes do not automatically run Think.

For a company with 20 repositories, Fyralis does **not** combine all source into one undifferentiated
graph. It builds an independently versioned graph generation for each selected repository and exact
commit:

```text
Company GitHub installation
        |
        +-- Repository A -> current default generation at commit A7
        +-- Repository B -> current default generation at commit B3
        +-- Repository C -> current default generation at commit C9
        |        ...
        `-- Repository T -> current default generation at commit T4

Optional open pull request:
Repository B / PR #94 -> base generation B3 + changed-file head overlay B4-pr94
```

The company-level retrieval surface is a trusted view over those separate generations. Repository
scope comes from the installed GitHub App, current installation generation, selected numeric
repository IDs and the Evidence visible in the current Think turn. The language model may ask a
natural-language code question, but it cannot choose an arbitrary tenant, repository, branch,
commit, generation or file.

Today, the operationally proven graph is primarily Level 0 and Level 1:

- exact repository/file/blob inventory;
- Python, Rust and Go Tree-sitter syntax structure;
- structural chunks and symbols;
- containment and neighboring-chunk relationships;
- lexical and exact-symbol retrieval;
- exact default-branch generations and changed-file PR overlays; and
- one-hop structural expansion with exact commit/path/line provenance.

Level 2 semantic relationships, broader Level 3 dependency navigation and Level 4 call/impact
analysis are deliberately incomplete or disabled. They should not be described as current general
capabilities.

One operational distinction matters: **today, installing the App does not automatically start a
deployed indexing worker**. In the qualified company-test path, an operator runs the protected
capture and composition commands after installation. Those commands can compose several selected
repositories. The production target automates the same per-repository lifecycle with bounded
workers, webhook wake-ups and reconciliation; that automation is not implemented yet.

## The four identities that must never be confused

Understanding the system starts with four different identities:

| Identity | Example | Why it exists |
| --- | --- | --- |
| Repository | numeric GitHub Repository ID `1353755231` | Stable source authority even if the repository is renamed or transferred |
| Commit | a full 40-character Git SHA | Identifies the exact source tree whose code may be returned |
| Graph generation | digest of repository, commit and analyzer policies | Identifies the exact interpretation of that source tree |
| Code node | file, symbol or chunk inside one generation | Identifies the exact retrievable structure and source span |

A commit alone is insufficient. Reprocessing the same commit with a different grammar, chunker,
dependency policy or embedding model can produce different graph output. Fyralis therefore derives
the generation ID from both source identity and every interpretation-affecting policy.

Conceptually:

```text
generation_id = hash(
    tenant,
    source installation and generation,
    GitHub Repository ID,
    exact commit,
    branch role,
    file-selection policy,
    Tree-sitter grammar bundle,
    chunking policy,
    optional SCIP/dependency/embedding policies,
    graph schema version,
)
```

This makes the graph immutable and reproducible. A new commit or a changed analyzer policy creates a
new generation; it never silently changes the meaning of an existing one.

## What happens when a company installs Fyralis for 20 repositories

### 1. Establish trusted scope

The company administrator installs the read-only GitHub App and selects specific repositories.
Fyralis records trusted configuration containing the tenant, source instance, GitHub installation,
installation generation, selected numeric Repository IDs, permitted read capabilities and secret
references.

The selected set is explicit. Installing Fyralis for 20 repositories does not authorize future
repositories automatically unless the company changes the configuration. Repository names are
display locators, not authority; numeric provider IDs are used for identity.

Before reading or returning code, Fyralis checks:

```text
active installation
+ expected installation generation
+ exact tenant and source instance
+ Repository ID is allowlisted
+ required Contents permission exists
+ current principal may access the repository compartment
```

### 2. Discover the exact default revision of each repository

For every selected repository, Fyralis resolves the current default branch and its exact head
commit. Each repository becomes an independent indexing job. A failure in Repository 7 must not
make an incomplete graph for Repository 7 appear valid, and it need not invalidate successfully
qualified generations for the other 19 repositories.

The intended production scheduler may process repositories concurrently within explicit CPU,
memory and API limits. The correctness model does not depend on concurrency: each repository has
its own authority, generation, receipt and atomic promotion boundary.

### 3. Acquire and inventory an exact source snapshot — Level 0

Fyralis acquires a source snapshot pinned to the exact commit into a private disposable workspace.
It inventories every path and blob before parsing anything.

The inventory records:

- normalized repository-relative path;
- content/blob digest;
- detected supported language;
- byte size;
- selected or excluded status; and
- an explicit exclusion reason.

Typical exclusions include binaries, invalid UTF-8, oversized files, symlinks, generated/build
directories, vendored dependencies and unsupported languages. Excluded files remain visible in
coverage accounting; they do not disappear silently.

Level 0 is valuable even without deeper parsing because it answers:

- Which exact files existed at this commit?
- Was a requested path indexed or deliberately excluded?
- Which files changed between generations?
- Can unchanged blobs reuse previous analysis?
- Is a retrieval result really from the claimed repository and commit?

### 4. Parse selected source and create structural chunks — Level 1

Tree-sitter parses supported Python, Rust and Go files. It supplies concrete syntax nodes and exact
source ranges. Fyralis converts those into its own stable graph contracts rather than treating the
Tree-sitter tree as the product database.

For a simplified file:

```python
class RateLimiter:
    def restore_checkpoint(self, stored):
        self.remaining = stored.remaining

    def allow_request(self):
        return self.remaining > 0
```

Level 1 may produce:

```text
File: src/rate_limit.py
  DECLARES -> Symbol: RateLimiter
  CONTAINS -> Chunk: class RateLimiter

Symbol: RateLimiter
  CONTAINS -> Symbol: restore_checkpoint
  CONTAINS -> Symbol: allow_request

Chunk: restore_checkpoint
  PARENT   -> Chunk: RateLimiter
  NEXT     -> Chunk: allow_request
```

Every chunk includes its exact path, line span, structural path, text digest and source text. Every
symbol includes its qualified name, kind and exact span. The important Level-1 edges are exact
syntax relationships such as contains, declares, parent, child, previous and next.

Level 1 is required because fixed-size text splitting loses program structure. A fixed window can
cut a function in half, combine unrelated functions or omit the enclosing class. Structural chunks
let retrieval return a coherent function or method and then add its parent or adjacent method when
that context is useful.

Tree-sitter does **not** generally know which cross-file function a call resolves to. A matching
name can be useful as a candidate, but it is not a precise call fact.

### 5. Optionally add deeper analyzer output

Higher graph levels are additive capability tiers. They do not replace lower levels.

| Level | Meaning | Main use | Current Fyralis position |
| --- | --- | --- | --- |
| 0 | Repository, file and blob inventory | Exact snapshot identity, exclusions, diffs, reuse and access | Implemented and qualified |
| 1 | Tree-sitter symbols, structural chunks and local structure | Coherent code retrieval, exact symbols, parent/neighbor expansion | Implemented for Python/Rust/Go and qualified on real repositories |
| 2 | Analyzer-resolved definitions and references, normally imported through SCIP or a qualified language service | Follow a reference to its definition across files; find exact incoming references or implementations | Strict import/service components exist, but no generally active qualified Rust/Go/Python semantic graph |
| 3 | Declared package/workflow dependencies plus explicitly approved repository mappings | Move from one repository/package to a known dependency without guessing from similar names | Implemented for limited manifest forms, but not generally composed into the company Think retrieval path |
| 4 | Qualified call and impact relationships for a specific language/toolchain | Blast-radius and “who calls this?” analysis | Not generally implemented or claimed |

The levels describe **authority and precision**, not merely more stored data.

#### Why Level 2 is separate

Tree-sitter can see that the token `restore_checkpoint` looks like a call. It usually cannot prove
which definition it invokes across imports, interfaces, traits, generated code or dynamic dispatch.
A language-aware indexer can sometimes resolve that relationship.

SCIP is a language-neutral format for definitions and references; it is not itself a universal
analyzer. A Python, Rust or Go indexer must produce a valid SCIP artifact. Fyralis then validates
coverage, source positions, producer identity and lint before importing any exact relationship.

Representative Python and Rust/Go whole-repository candidates did not pass Fyralis's strict
quality gates, so they were not promoted merely because they produced output. A bounded Go
language-server exact-definition candidate has been qualified locally, but it is not a general
persisted Level-2 graph or part of deployed retrieval.

#### Why Level 3 requires approval

A manifest can exactly declare that repository A uses package `example-cache`. It does not prove
that a similarly named repository owns that package. Fyralis stores the declaration separately
from the mapping:

```text
Repository A -> DECLARES_DEPENDENCY -> package:example-cache
package:example-cache -> CATALOG_APPROVED -> Repository B
```

The second relationship requires an explicit approved mapping. This prevents a name match from
becoming company architecture truth.

#### Why Level 4 should be narrow

Precise call and impact analysis depends heavily on language, build configuration, generated code,
conditional compilation, interfaces and dynamic dispatch. Fyralis should only claim it for an exact
qualified tool/language combination. Otherwise, the graph may use a relationship only as a search
candidate and must not describe it as a factual call edge.

### 6. Validate and atomically publish the generation

The builder validates file counts, parse failures, graph integrity, digests, current installation
authority and the repository's target commit. It records a content-free build receipt containing
coverage and error digests.

Generation states are:

```text
BUILDING -> READY -> CURRENT -> RETIRED
              |
              `-- PR overlays remain READY and are selected explicitly
```

No query may see a `BUILDING` generation. For the default branch, successful validation atomically
makes the new generation current and retires the former current generation. A crash before that
swap leaves the prior complete generation serving queries.

For an open pull request, Fyralis does not replace default-branch truth. It keeps the current base
generation and builds a separate `pull_request_head_overlay` containing only the changed head files.
The effective PR view is:

```text
unchanged files = current exact base generation minus changed paths
changed files   = exact PR-head overlay
deleted files   = absent
renamed files   = old path excluded, new path taken from head
```

This is why Fyralis does not need to index every branch. It fully indexes current default truth and
adds bounded overlays for relevant open PRs.

## How the graph stays current

Suppose Repository A moves from commit A7 to A8.

```text
Current generation A7
        |
        v
Stage generation A8
  unchanged blob -> reuse content-addressed parse/chunks/optional vectors
  changed blob   -> parse and chunk again
  added blob     -> add
  deleted blob   -> omit
  changed manifest -> recompute affected dependency declarations
        |
        v
Validate graph, coverage, GitHub head and installation generation
        |
        +-- still current and authorized -> atomic A7-to-A8 promotion
        `-- superseded or revoked        -> never publish A8
```

The graph is content-addressed internally, so unchanged blobs can reuse their analysis. This is
important for 20 large repositories: a one-file edit should not require reparsing every unchanged
file. Some analyzers have wider invalidation rules, however. A project-wide semantic index may need
to re-resolve more than the changed file, and changing a grammar or chunking policy always creates a
new full generation.

The intended production lifecycle uses webhook wake-ups plus periodic reconciliation. Webhooks
provide low latency; reconciliation repairs missed events and checks current repository inventory,
default heads, permissions and failed generations. The current company-test lane is a protected
direct/local acquisition and composition path, not a deployed continuous worker. Production
webhook, scheduling, S3/Kafka custody and operational recovery remain future work.

Access changes are independent of content identity. If the installation is suspended, a repository
is removed or permissions narrow, the current projection is hidden immediately even though its
immutable derived rows may remain until asynchronous retention cleanup. Every build and retrieval
rechecks current authority; old possession of a graph generation is not continuing permission to
read it.

## How a model request becomes exact code excerpts

The retrieval path deliberately separates model judgment from trusted scope selection.

### Responsibility split

| Component | Responsibility |
| --- | --- |
| Think model | Decide that implementation context is materially missing; ask a bounded natural-language question and cite already-issued opaque Evidence handles |
| Turn-local handle resolver | Convert only issued opaque handles to canonical Evidence IDs |
| Trusted snapshot selector | Derive Repository and default-versus-PR scope from Evidence, registered graph receipts and current authority |
| Query planner | Derive bounded lexical terms and exact-symbol candidates from the natural-language question |
| Code-index reader | Execute lexical/symbol reads against exact authorized generations |
| Graph expander | Add bounded same-generation structural neighbors |
| Context assembler | Remove overlap, allocate budgets across questions and hydrate exact source excerpts |
| Think model | Read the returned code and combine it with Evidence; code alone cannot authorize a State write |

The model controls the question, not the security or source identity.

### Example

Think sees an authorized PR record saying:

```text
“Add bounded retry behavior to Jira capture.”
```

The Evidence does not contain the exact retry count or delays. The model asks:

```json
{
  "needs": [
    {
      "question": "What are the retry attempts, delays, and exhaustion behavior?",
      "evidence_handles": ["e_pr3"]
    }
  ]
}
```

The following then happens:

```text
1. Resolve e_pr3 inside this frozen Think turn.
2. Confirm it is authorized GitHub Evidence for Repository R and PR #3.
3. Select the registered unmerged PR #3 effective view.
4. Derive bounded lexical queries such as retry, attempt, delay, exhaustion.
5. Derive exact-symbol candidates found in the question or likely implementation subject.
6. Search PR changed-head chunks first.
7. If either lexical or exact-symbol search finds the head, discard base fallback.
8. Otherwise search current base minus every changed path.
9. Expand up to one hop through exact Level-1 structural edges.
10. Remove overlapping excerpts and enforce per-excerpt and total budgets.
11. Recheck overlay selection and current authority.
12. Return exact code text with Repository ID, commit, generation, path, lines and digest.
```

The model might receive:

```text
Repository: R
Commit: exact PR head H
Path: src/retry.py
Lines: 41-72
Routes: lexical, exact_symbol, structural_graph

DEFAULT_ATTEMPTS = 3
delays = [2, 4]
...
```

It can now explain that the implementation makes three total attempts, waits two and four seconds,
and stops after the third failure. The final durable State operation must still cite canonical
Evidence; the excerpt is bounded interpretation context, not a new source event.

### What each graph level contributes during retrieval

```text
Natural-language question
        |
        +-- Level 0: choose exact repository/commit/path inventory; reject excluded paths
        |
        +-- Level 1 lexical: rank chunks whose path/text matches the question
        |
        +-- Level 1 symbol: find exact function/class/method names
        |
        +-- Level 1 graph: add parent, child or adjacent structural context
        |
        +-- Level 2, when qualified: follow exact cross-file definition/reference links
        |
        +-- Level 3, when approved: cross into a declared and owner-mapped repository
        |
        `-- Level 4, when qualified: follow precise callers/callees or impact paths
```

Without Level 0, Fyralis cannot prove which version it returned. Without Level 1, it can find text
but cannot reliably preserve function/class boundaries or structural context. Level 2 improves
cross-file navigation. Level 3 supports explicit cross-repository architecture. Level 4 supports
precise blast-radius questions. Most routine code-context questions do not require Level 4.

### How multiple repositories are handled

A company installation may expose many authorized repository generations, but one code question is
not allowed to search arbitrary repositories merely because they belong to the company. The
Evidence handles and trusted Repository commitments establish the initial scope.

Current retrieval can serve several repositories in one company/Think composition, but each need
must remain grounded to an exact authorized repository or PR view. A broad question should be split
into bounded needs. Cross-repository traversal requires either an explicit application-selected
scope or an approved Level-3 dependency mapping. Similar names and model guesses never create
cross-repository authority.

Per-question, per-file, per-repository, excerpt-count and total-character limits prevent one large
monorepo or weak match from consuming all model context. Results are interleaved across needs, and
overlapping spans from the same file are removed.

### Does the model read actual code?

Yes. After trusted retrieval selects and hydrates a result, the model receives bounded actual source
text, not only an embedding or graph summary. It also receives exact path and line provenance.

The model does not receive the entire repository. Embeddings, lexical scoring and graph edges are
candidate-selection mechanisms. Exact values—retry counts, timeouts, flags or constants—come from
the hydrated source excerpt at the selected commit.

## Is the graph maintained mainly for retrieval?

Yes. The graph is a **derived retrieval projection**. Its main product purpose is to find and assemble
the smallest useful, version-correct code context for questions and Think.

It also serves four supporting purposes:

1. **Incremental maintenance.** File/blob identities show what can be reused and what must be
   rebuilt.
2. **Authority and lifecycle.** Repository, generation and access bindings prevent stale or revoked
   code from being returned.
3. **Provenance and audit.** Every excerpt can be traced to an exact Repository, commit, generation,
   path, line span and content digest.
4. **Coverage honesty.** Parse failures, exclusions, unresolved references and unavailable graph
   tiers remain explicit, so missing edges are not mistaken for proof that no relationship exists.

The graph is not maintained to become a second copy of company truth. It is rebuildable and may be
deleted and recreated from an authorized source snapshot. It cannot create company Objects, mutate
State, assert that code deployed, or prove that a PR was approved.

## What is implemented versus still planned

### Implemented and evidenced

- Exact generation identities tied to tenant, source, installation generation, Repository, commit
  and analysis policy.
- PostgreSQL storage for generations, files, chunks, symbols, edges, coverage and receipts.
- Atomic default-generation promotion and isolated ready PR overlays.
- Python, Rust and Go Tree-sitter Level-1 extraction.
- Deterministic path selection and explicit exclusions.
- Content-addressed reuse of unchanged analyses.
- Lexical, exact-symbol and one-hop structural retrieval.
- Multi-repository company composition under one installation.
- Default-branch plus exact open-PR effective views.
- Opaque Evidence-handle-scoped `search_code_v2` inside one Think session.
- Repeated current-authority checks and source-free retrieval-use receipts.
- Real private-repository qualification and real public Alpen Rust/Go scale tests.
- A live exact-PR comparison where two head excerpts correctly grounded retry behavior.

### Implemented as disabled or partial components, not general active behavior

- A pinned local code-embedding persistence/search candidate. It is not installed or activated by
  default and the model artifact is not distributed by the application.
- Strict Python SCIP import contracts. The representative Python artifact failed lint and was not
  admitted.
- Rust/Go semantic-index experiments. Whole-repository artifacts failed strict qualification.
- A bounded Go language-server exact-definition service candidate. It is not a persisted general
  graph or deployed caller.
- Limited manifest/workflow dependency extraction and owner-approved repository mappings. These do
  not yet provide general cross-repository Think traversal.

### Still required for production operation

- Continuous webhook/reconciliation workers and bounded scheduling across customer repositories.
- Production immutable/versioned source custody instead of operator-provided clean checkouts.
- S3/Kafka custody and delivery parity, recovery, redrive and operational monitoring.
- Live qualification of pagination, rate behavior, permission narrowing, repository removal,
  installation-generation changes, deletion ambiguity and force pushes.
- Measured large-company resource policy for many repositories and monorepos.
- Production retention and purge of retired/revoked graph generations.
- Language-by-language Level-2 qualification where real questions justify it.
- Wider Level-3 manifest coverage and a governed repository-mapping lifecycle.
- Level-4 call/impact support only for separately qualified language/tool combinations.
- An optional live v35 Think comparison to measure whether exact trigger-Evidence coverage preserves
  broad batch quality after code Search.

## Practical mental model

The simplest accurate way to think about the architecture is:

```text
GitHub is the source of code bytes and repository authority.

A graph generation is a versioned map of one repository at one exact commit.

Tree-sitter turns code into structurally coherent places to search.

Deeper analyzers may add more precise roads between those places, but only after qualification.

The model asks where to look using a natural-language question and already-issued Evidence handles.

Trusted Fyralis code decides which repository, revision and paths may be searched.

Retrieval uses text, symbols and graph relationships to choose a few chunks.

The model reads those actual chunks and uses them as context, while Evidence remains the authority
for durable company State.
```

For the immediate GitHub company-test path, this architecture is complete enough to provide useful,
version-correct code context from default branches and open PR changes. Production readiness is now
mostly an operational lifecycle and transport problem. Deeper graph levels should be added only
when measured company questions require navigation that Level 0/1 retrieval cannot answer reliably.
