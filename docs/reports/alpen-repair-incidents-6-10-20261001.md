# Alpen continuation: grouped review of incidents 6–10

The one-call worker stopped five times after the first grouped review. No
failed batch published a route or executed a repair call. All stopped bundles,
databases and receipts remain preserved.

| Incident | Run, batch | Observed mechanism | Disposition |
| --- | --- | --- | --- |
| 6 | V53, 141 | Authorized Goal pagination crossed a fixed lifetime text cap. | Removed the cap; provider-free over-cap test passed. |
| 7 | V54, 142 | The CLI hit 1200 seconds; eight tools finished by 164 seconds, then it went silent. | No host defect evidenced; unchanged-code V55 retry completed. |
| 8 | V55, 146 | Twenty-five tools finished by 828 seconds, leaving little time before the 1200-second deadline. | Raised only the qualification worker deadline to 1800 seconds; V56 unchanged-code retry completed. |
| 9 | V56, 150 | Goal lookup issued original Evidence support, but the narrow Evidence reader rejected it. | Fixed the cross-tool issuance contract; V57 completed with exact 14/14 routes. |
| 10 | V57, 151 | Thirteen tool operations finished by 290 seconds, then the CLI went silent until its 1800-second deadline. | No proposal exists; investigate and retry from an isolated clone. |

Incidents 6 and 9 were separate, reproducible host defects. Their fixes have
focused provider-free proof and subsequent mechanical live completion. Incidents
7 and 10 share a provider/CLI symptom: successful tools followed by no CLI
progress for about 1037 and 1510 seconds respectively. Incident 8 differs:
the model spent much of its call on sequential lookups. All three timed out
before a proposal; saved diagnostics do not show a failed tool or host-side
validation. Prompt size alone does not explain the pattern: successful retries
of batches 142 and 146 had larger initial prompts, but used fewer tool calls.

There is no evidenced common host code defect to patch across these five
incidents. Increasing the deadline again would not address the 25-minute
silent interval in incident 10, and shrinking retrieval or changing model
quality based on these samples could lose useful context. Preserve the frozen
model, runtime and one-call stop rule. Retry batch 151 once on an unchanged-data
clone; no saved proposal can be replayed. If the same batch again stalls after
successful tools, keep that bundle and investigate the provider path and
context/tool volume before another retry. This is an operational conclusion,
not proof that the semantic answers are correct.

V57 batch 151: initial prompt 162,404 characters, output schema 13,562 JSON
characters, 13 completed tool operations totaling 64.1 seconds host tool time,
137,158 structured tool-result bytes, last tool and CLI progress at about 291
seconds, then no progress until the 1800-second call deadline. One physical
model call, zero repairs, no completed response, and 0/16 routes published.
