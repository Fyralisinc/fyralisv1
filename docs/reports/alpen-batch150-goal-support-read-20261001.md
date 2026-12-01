# Alpen V56 batch 150: Goal support read rejected

V56 completed batches 146–149 with exact route publication. Batch 150 stopped
inside its first physical model call after two Searches, two Goal lookups, and
two Object lookups. The next batched `read_evidence` requested three handles.
Two had been issued as Search Evidence cards; the third had just been shown in
a Goal lookup result's `basis_evidence`. The Evidence reader rejected the entire
call as `evidence_read_unavailable`. No repair call or proposal followed, and
the batch published no routes. The V56 bundle and database are preserved.

The host had two inconsistent issuance rules. The Goal wire correctly exposed
supporting original Evidence handles, but the provider's narrow reader and
shared session allowed reads only for Evidence card handles. The model's read
was consistent with the context it received. This was an implementation defect,
not a citation-format issue or a semantic judgment failure.

Both boundaries now include Evidence support from Goal definitions actually
visible in the current turn, including history-only definitions. Every read
still rehydrates precisely the requested Evidence under the frozen snapshot
and current principal, so a revoked or unknown handle fails. The reader does
not prepare State/Goals or broaden document-section navigation. Tests cover
the provider lookup-to-read path, PostgreSQL hydration and revocation, and
unissued handle rejection. The original model call had no completed proposal,
so its response cannot be replayed without another model call.

Earlier gates tested reading Evidence cards and reading Goal pages separately.
They did not exercise a Goal support reference passed into `read_evidence` in
the same native session. The new cross-boundary regression closes that gap.

V57 cloned V56's completed-through-149 database without canonical edits and
verified 24,163 frozen routes pending. Batch 150 then completed in one physical
call, zero repairs, 357.1 seconds total, with exact 14/14 route publication.
This demonstrates mechanical completion under the changed read contract; it
does not assess semantic answer quality.
