# Shared Ask on the pilot fork

Every new free-text Ask turn goes through the configured model before an answer, recommendation, clarification, or operation is selected. The previous view supplies authorized context. A new turn can change topics. Reopening a saved reply and replaying an issued request use their existing native read paths.

The signed Analytics baseline gave identical replies to “Which inventory transfers are overdue?” and “Why are these inventory transfers overdue?” It rejected “What does this mean for what we should do next?” The shared browser gate repeats all three questions against the same export. It then changes topic in that same conversation. The workflow gate also checks the original report follow-up, restoration after a failed interpretation, and reuse on independently imported invoice C.

## Implementation

- Authenticate and admit the original message and parent using the existing Ask request journal. Claim interpretation once under the request lock. Preserve the decision before dispatch. A lost model contact never causes the same message to spend again.
- Base routing on the new message, authorized conversation, current Work or Goal, and the selected native report when applicable. The model can offer retrieval wording for a reference such as “this.” The submitted text remains the user's question.
- For company and Goal questions, use existing grounded synthesis or the selected saved record. For a selected Work item's status or result, answer from its current version, completed operations, and verification record. A model interpretation of an instruction still passes through the existing native operation, current revision, and approval checks.
- For Analytics and invoice records, read and pin the native snapshot before presenting facts to the model. Recheck access to the exact source on saved reads. The native calculation and its original download remain available with the explanation.
- Use the same model stage for the invoice workflow. Preserve the current workflow revision, independent expectation, eligibility to save, and exact saved-version proof. Historical reads and explicitly issued native controls keep their receipts. Provider-disabled fixtures keep their explicit native-read behavior.

There is no schema migration, new worker, or change to customer deployment. The existing Ask request journal and Work worker retain their lifecycle. The model call path uses the installed provider and its existing admission controls.

## Acceptance

Run `scripts/qualify_packaged_pilot.py` against the sealed Jagadamba release with `--journey jagadamba-shared-ask` and `--journey jagadamba-text`. For each journey, run the deterministic browser first and supply its generated `g2.json` to the real run. The runner checks the release, synthetic source inputs, configuration, and runner sources before physical dispatch. Its observed model messages must exactly match the signed new text turns. Model answers are qualified on these scenarios using simulated sources.

The shared journey checks company Ask, Analytics, a verified Work item, a saved Goal, and workflow creation and execution. The separate invoice journey checks correction, independent validation, publication, and exact-version reuse on three distinct invoices. Customer rollout requires its own approval.
