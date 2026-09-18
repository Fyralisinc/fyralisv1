# CocoIndex Alpen repository qualification

Date: 2026-09-18

## Conclusion

The opt-in CocoIndex profile passed the CX-3 representative local gate on the exact retained
`alpenlabs/alpen` tree at commit `3ff81c5b69ee3d791e11c62dc272ed5989b81e6c`. It selected 885 of
926 files, built and atomically published one graph in 28.14 seconds, remained below the 2 GB
process-memory bound, had no dangling edge references, replayed deterministically and passed all six
frozen lexical retrieval probes.

This is enough evidence to propose the CocoIndex profile for a separate application-selection
boundary. It is not production qualification. It does not authorize a deployed default change,
customer data, provider access, model use, Think activation or deletion of the owned comparison path.

## Exact input and custody

No provider was contacted. The runner used the retained repository tree from the earlier exact
public qualification and recomputed the complete owned-profile graph before doing any CocoIndex
work. That recomputation was byte-for-byte equal to the frozen baseline graph, including inventory
digest `a6b59cab7f3a7e0c74bc9d3c651a0cbb71aa75402c8df7e96a73bb58a30a1465`.

The content-free mode-0600 receipt is retained outside the checkout at:

`/home/sarthak/fyralis-cocoindex-qualification/20260918-alpen/qualification-receipt-v2.json`

The run used a freshly migrated disposable PostgreSQL database and synthetic local credentials. No
GitHub credential, model, Think path or production system was used.

## Results

| Metric | Owned Rust/Python profile | CocoIndex profile | Interpretation |
| --- | ---: | ---: | --- |
| Total files inventoried | 926 | 926 | exact same retained tree |
| Selected files | 727 | 885 | +158 files; 95.6% of inventory selected |
| Parsed/published files | 727 | 885 | no recorded build failures |
| Chunks | 12,151 | 5,555 | larger generic chunks reduce retrieval records by 54.3% |
| Symbols | 11,428 | 11,428 | Rust/Python symbol enrichment was preserved exactly |
| Edges | 59,470 | 47,237 | fewer chunk topology edges; no dangling references |

The CocoIndex language distribution was 634 Rust, 93 Python, 86 TOML, 29 YAML, 15 Bash, 15
Markdown and 13 JSON files. The old profile selected only Rust and Python. The 41 honest exclusions
were 35 unknown-language text files, four detected languages without a bundled grammar (Nix and
gitignore files), one binary and one file over the existing size bound.

The six frozen retrieval probes covered Rust implementation, checkpoint State, Python/TOML project
configuration, workspace configuration and shell/workflow operation. All six returned their expected
path within the bounded top-20 result set. Exact-path ranks were 2, 1, 3, 1, 1 and 3 respectively.
The receipt contains paths and counts, not source text.

The complete build plus same-generation replay took 28.135896 seconds on this host. Process peak RSS
was 763,883,520 bytes against a 2,000,000,000-byte bound. This is a one-host engineering observation,
not a production latency or capacity SLO.

## Defect found and corrected

The first provider-free test found that cached CocoIndex chunks used a profile-specific node-ID
domain while the shared cache rebinder used the canonical graph node-ID domain. A same-generation
replay therefore produced a different graph digest and correctly failed closed. The implementation
now derives CocoIndex chunk and topology-edge IDs with the existing canonical graph domains and
inputs. The permanent database qualification test proves exact same-generation replay, and the
representative Alpen replay passed.

No historical production graph exists for the opt-in profile, so this correction requires no data
migration. The earlier CX-2 commit remains historical engineering evidence; the corrected behavior
is closed in CX-3.

## What this proves

- The exact retained Alpen tree is processed without provider or model access.
- Generic parsing materially broadens useful file coverage while retaining existing Rust/Python
  symbol lookup.
- Existing Fyralis generation authority, cache, atomic publication and lexical retrieval operate on
  the new chunks.
- The published graph is internally referentially coherent and deterministic for exact replay.
- The measured resource use is acceptable for this local representative run.

## What remains open

- CocoIndex does not expose syntax-error diagnostics through the selected splitter API. The receipt
  states that limitation and must not be described as syntax-clean proof.
- The graph still has Level-1 syntax/topology plus the previously qualified enrichment; CocoIndex
  does not add call, reference, implementation or cross-repository semantics.
- TypeScript, Java, Solidity and other languages are covered by immutable component fixtures, not by
  this Alpen-scale corpus.
- Semantic/vector retrieval, model behavior and Think quality were unchanged and untested here.
- Multi-repository throughput, production recovery, deployed packaging/resources and customer access
  remain separate gates.
- The app still selects the owned profile. A separate boundary must switch that exact identity,
  rerun app regressions and then decide which old generic code/dependencies can be removed without
  deleting the measured Python/Rust/Go symbol enrichment.
