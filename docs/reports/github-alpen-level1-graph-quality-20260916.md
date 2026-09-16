# Alpen public Repository Level-1 graph quality report

Date: 2026-09-16

## Conclusion

The Rust and Go graph is reliable as a deterministic syntax inventory and structural chunk index.
It is already useful for exact symbol lookup, finding the source span that defines a type/function/
method, and expanding to lexical parent/child or neighboring chunks. It is not yet a complete code
relationship graph. It cannot answer call-chain, implementation, dependency-impact or cross-file
reference questions with exact authority.

The measured quality is therefore:

| Dimension | Assessment | Evidence |
| --- | --- | --- |
| Selected-file parsing | Strong | 1,480/1,480 selected files parsed without a Tree-sitter error |
| Determinism | Strong | exact Alpen rerun produced a byte-identical receipt |
| Structural integrity | Strong | zero duplicate IDs, dangling edges or symbol/span-name mismatches |
| Definition discovery | Useful | 20,355 symbols across representative Rust and Go repositories |
| Within-file navigation | Useful but uneven | Rust has exact syntax containment; Go has declaration and chunk-neighbor edges but no type-to-method containment |
| Cross-file semantics | Absent | zero exact cross-file references, calls, implementations or impact edges by design |
| Organizational truth | Not established by Go run | `alpenlabs/gnark` is a public fork and qualifies Go scale/parser behavior, not Alpen ownership or decisions |

This passes the Level-1 gate. It does not pass Level 2 or justify feeding code relationships into
State/Think.

## Exact inputs and custody

The qualification used unauthenticated read-only GitHub endpoints and exact commits. No GitHub App,
credential, provider write, database write, model call or Think run occurred. Raw archives were held
only in disposable temporary directories. Content-free mode-0600 receipts are preserved outside the
checkout:

- `/home/sarthak/fyralis-github-public-qualification/20260916-alpen-rust/qualification-receipt.json`
- `/home/sarthak/fyralis-github-public-qualification/20260916-alpen-rust-replay/qualification-receipt.json`
- `/home/sarthak/fyralis-github-public-qualification/20260916-gnark-go/qualification-receipt.json`

| Repository | Role in this test | Repository ID | Exact commit | Archive SHA-256 |
| --- | --- | ---: | --- | --- |
| `alpenlabs/alpen` | first-party representative Rust system | 795558005 | `3ff81c5b69ee3d791e11c62dc272ed5989b81e6c` | `270ea8586eab7e0c0f559af5f5ef2657ab72b13f38333fdffbb1270fededbd95` |
| `alpenlabs/gnark` | representative Go fork/toolchain corpus | 986979814 | `56ce84b08e0e53c3e6324fc51bf5220c7c1f224e` | `bb61ac8688e5953c7675c50e26f6981d40972b8a25e4cbcf19675d34d71647c8` |

The public metadata checks verified both repository IDs, names, visibility and exact commits. Alpen's
default branch was `main`; the gnark fork's was `master`. Neither repository was archived.

## Measurements

| Metric | `alpenlabs/alpen` | `alpenlabs/gnark` |
| --- | ---: | ---: |
| archive bytes | 3,382,497 | 6,567,401 |
| extracted bytes | 9,240,372 | 14,280,658 |
| inventory files | 926 | 1,064 |
| selected Python/Rust/Go files | 727 | 753 |
| parsed files | 727 | 753 |
| failed files | 0 | 0 |
| symbol-bearing files | 702 | 709 |
| chunks | 12,151 | 9,680 |
| symbols | 11,428 | 8,927 |
| structural edges | 59,470 | 43,217 |
| duplicate IDs | 0 | 0 |
| dangling edge references | 0 | 0 |
| symbol/span-name mismatches | 0 | 0 |

The Alpen selection comprised 634 Rust and 93 Python files. The gnark selection comprised 753 Go
files. Alpen excluded 197 unsupported text files, one unsupported binary and one file above the
current 1 MB per-file analysis bound. Gnark excluded 294 unsupported files, 15 unsupported binaries
and two files above the bound. Those exclusions are truthful coverage gaps, not parser successes.

Rust extraction produced 684 structs, 164 enums, 91 traits, 998 impl blocks, 4,368 methods, 3,636
functions and smaller sets of modules, types, constants and statics. The Rust graph includes 6,548
syntax-proven symbol-containment edges. Go extraction produced 1,586 types, 3,993 receiver methods
and 3,348 functions. Go produced no symbol-containment edges because receiver methods are separate
top-level syntax declarations; their receiver-qualified names are exact, but this Level-1 graph does
not resolve them back to a type declaration.

## What is good enough now

For a question such as “where is the block verifier defined?” Fyralis can search exact or lexical
symbol/chunk records and return the exact file and line span. For “show the code around this method,”
the parent/child and previous/next chunk edges provide deterministic nearby context. The results are
bound to repository ID, commit, parser/chunking policy and generation identity, so rebuilding a new
commit cannot masquerade as the old graph.

The zero parse failures across two non-trivial cryptographic/blockchain repositories are strong
evidence that the pinned grammar versions handle the current source syntax. Zero duplicate IDs,
dangling references and name/span mismatches show that the emitted graph is internally coherent.
Byte-identical Alpen replay shows deterministic acquisition and analysis for the same commit.

## What remains weak

Tree-sitter identifies syntax, not what names mean across a build. The current graph does not know:

- which function calls another function;
- which imported symbol a use refers to;
- which Rust impl satisfies which trait in the compiled program;
- which Go type satisfies an interface;
- which tests exercise a changed function;
- which workflow/package depends on a changed crate or module;
- which files in another repository are affected;
- macro-expanded Rust definitions and references; or
- generated/build-tag/feature-specific program variants.

Fields, enum variants, Go interface method specifications, constants/variables and anonymous
functions are also not first-class symbols in this initial policy. Large excluded source files need
manual classification before increasing the bound; raising it blindly would weaken resource
control. The receipt's 100% parse figure applies only to selected files, not all repository files.

The edge totals should not be misread as semantic richness. Most edges represent file declaration,
chunk parent/child and lexical previous/next relationships. They are valuable retrieval topology,
but they do not establish program dependency or impact.

## Recommended next graph boundary

Do not broaden Tree-sitter node coverage indiscriminately. The highest-return next step is a
Level-2 Rust/Go evaluation with language-native build intelligence:

1. For Rust, evaluate a rust-analyzer/rust-project or qualified SCIP pipeline on the exact Alpen
   commit, recording feature/toolchain inputs, completeness, time and peak memory.
2. For Go, evaluate a `go/packages`/`gopls` or qualified SCIP pipeline on the exact gnark commit,
   including build tags and module resolution.
3. Freeze 30–50 answerable questions covering definitions, references, callers, trait/interface
   implementations and change impact before comparing Level 1 with candidate Level 2.
4. Import only exact, tool-proven relationships with a distinct authority and generation policy.
   Keep unresolved or heuristic links explicitly non-authoritative.
5. Repeat access, replay, failure, resource and incremental-change gates before enabling any model
   retrieval path.

Until that boundary passes, Fyralis should describe this as a high-coverage structural index, not a
complete code graph.
