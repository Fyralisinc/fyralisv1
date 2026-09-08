# Learning proposal shape recovery — 2026-09-08

The revised transfer run saved its first20-record State batch, then returned a Learning conclusion
with a null `proposal.dimension`. The typed contract correctly rejected that incomplete conclusion;
the provider schema had nevertheless allowed null. The raw response and source failed database remain
preserved in the temporal-trajectories worktree.

The current provider schema now requires a nonempty dimension whenever a proposal object is returned.
Its schema identity is `learning-hypothesis-wire-v2`; both old/current-contract and revised policies
use this common provider. Investigation labels do not become learned State. Search/no-candidate still
use null proposals, and typed historical receipt decoding remains unchanged. No semantic prompt
wording, learned-belief support rule, database schema or persisted Learning contract changed here.

The recovery helper can explicitly fork and retry one failed protocol response. In a new disposable
clone it preserves the failed attempt in the recovery receipt, resets only that failed attempt slot,
and leaves completed Search and observed State intact. It never imports an invented dimension or
changes the proposed claim by hand. The replacement must come from the live model and pass normal
validation and admission. The source failed journal, response bytes and manifest remain unchanged.
This is assisted qualification; it is not uninterrupted execution proof.

68 provider/reference-repair/recovery tests and a four-stage provider-free transfer run pass.
Live retry and downstream transfer continuation are pending at this implementation checkpoint.
The temporary recovery checkout keeps the other baseline tests on unchanged source. Its source
commit is to be integrated into codex/temporal-trajectories after those runs settle; retain its run
artifacts and provenance before removing any checkout or database.
