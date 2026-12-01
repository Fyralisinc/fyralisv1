# Bounded real-source Learning value trajectory — stopped before Learning

2026-09-23. The reviewer-recommended diagnostic was frozen and started with a new isolated Alpen database. Its first native Assimilation call timed out at the predeclared 600-second deadline. No Learning pass, second wave, or downstream comparison ran. The result locates an **execution/intake barrier in this test**, not a Learning depth failure or a negative finding about incremental Learning value.

## What was frozen

The [protocol](../plans/fyralis-v1-learning-real-source-two-wave-value.md) separated four scores: autonomous question choice; source-grounded explanation; retention and revision; and downstream value over ordinary source-based answering. Operational explanation and cross-case comparison were distinct criteria. Founder surprise was explicitly unscored without a real founder baseline. The downstream design called for neutral questions under no company context, ordinary State/Evidence, and identical access with retained Learning. It set a ten-call campaign limit, a 600-second per-call deadline, 4 million reported input tokens and 60,000 output tokens, with no automatic retries or tuning.

Source selection was metadata-only from the previously sealed Alpen Slack/Jira snapshot. Four broad Slack channels and Jira issue snapshots supplied 13 exact records in each wave. Wave 1 contained versions last updated before August 1; wave 2 was copied and hashed but not imported before wave-1 Learning. Two of the 26 selections overlapped the prior pilot because the relevant bins had only one eligible record. Total selected source body length was 28,889 characters. The private selection manifest records exact locators, timestamps, bytes and hashes; no topic or expected-answer words selected the sources. The earlier document-derived baseline was retained as an evaluator proxy, not shown to the model and not represented as founder testimony.

A frozen copy of 383 source/migration/source-record files and a later frozen runner manifest identified the current code, selected records, model `gpt-5.6-sol` at medium effort and CLI version. The new database `fyralis_learning_value_20260923_01` began empty. Preparation applied the frozen migrations and imported all 13 wave-1 Evidence records through the existing source adapters. Readback found 13 Evidence items, zero observed or synthesized State, and zero inquiries. Wave-2 Evidence was physically absent.

Preparation had two script errors before any provider call: a syntax error in the private source selector and an obsolete `SharedIdentityBatchRunner` constructor argument. Both were corrected, the empty first preflight database was dropped and recreated, and their failure/start receipts were kept. The frozen selection, source bytes and live model inputs were not changed in response to a semantic output.

## The one attempted live call

The first batch submitted seven of the 13 wave-1 Evidence IDs through the current `SharedIdentityBatchRunner` and native provider. The actual request used 66,336 prompt bytes. The saved event journal contains 193 external events and 15 native MCP tool calls: two Object lookups, nine identity-decision calls, two Searches and two investigation lookups. Six identity-decision results were rejected and three accepted. Recorded repair issues included mention/trigger-quote mismatch and an author-fallback mismatch. By the timeout, the session had progressed past identity work and into Search/investigation lookup; it had not returned a final completed batch response.

The CLI hit `CodexCliTimeout: Codex CLI exceeded the 600s deadline`. Its recorded final output was zero bytes and no completed model turn usage was reported. Input/output token usage is **unknown**, not zero. The event journal hash is `6b4b95210a14c86fa95aa6393b1259cff86fec463671596ab1334651f8f708ef`. The selected-source manifest hash is `38255b9ce65036ec26567577817fd4d110de4cda1d041ae11120e0751fb14e09`.

Database readback after failure still showed 13 Evidence items, zero observed State, zero synthesized State and zero investigations. No completed batch receipt or wave-1 Learning start receipt exists. Some identity work may have been durably staged; the test makes no semantic outcome claim from an unfinished batch. The private timeout process stopped through the transport deadline. No subsequent call was made.

## Interpretation and stop

The first observable barrier in this frozen campaign is completing ordinary real-source intake within the call deadline. The event sequence shows multiple identity repairs and subsequent Search, but does not isolate the cause of the total elapsed time. The call did not stall before all tool use. A shorter timeout, different source grouping, scripted State or resumption after timeout would alter this experiment; none was introduced here.

The reviewer’s deeper product question remains unanswered: this attempt did not test whether Learning independently chose a consequential question, explained a cross-time mechanism, revised it after later evidence, or improved a downstream answer. The earlier native and synthetic results remain separate evidence; no verdict from them is imported into this test.

A future attempt should first demonstrate a complete ordinary intake path for the exact frozen real-source slice, or start from a separate already completed and time-correct real-source checkpoint. It should preserve physically separated waves and leave founder novelty unscored without a founder. That is a proposed prerequisite, not a repair or rerun executed by this report. Do not turn this timeout into another prompt hypothesis or claim the core Learning issue was fixed or disproved.

## Receipts and lifecycle

Private bundle: `/Users/rachinkalakheti/fyralis-company-trial-alpen/learning-value-two-wave-20260923-01/`. Inspect `selection.json`, `freeze.json`, `prepare-result.json`, `wave1-assim1-call-1-request.json`, `wave1-assim1-events.jsonl`, `wave1-assim1-failure.json`, `usage.json` and the frozen `runtime/`. The private material contains company Evidence and should remain in its existing controlled location. The bundle also retains both preflight corrections.

Added this protocol, report and private isolated evidence/receipts; updated current/journey. No active runtime, prompt, tool contract, schema, migration, configuration, test suite, background worker or compatibility path was changed. The running Alpen pilot and historical Learning bundles were untouched. Nothing was superseded or deleted except the empty isolated preflight database created by the failed preparation attempt. No new architectural decision or validated causal lesson requires a decisions/learnings entry. The incomplete campaign is closed at its declared execution stop, not left as a claimed product qualification.
