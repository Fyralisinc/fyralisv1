# Goal-to-Work repair after the Alpen path tests

The failed Alpen run exposed the same design problem at three handoffs. A later
stage received a weaker version of what an earlier stage already knew. The
model had to reconstruct the Jira issue identity, Work lost the host's exact
stop reason, and a compatibility controller treated an omitted result body as
unfinished work.

| Requirement | Cause and affected paths | Executed proof |
| --- | --- | --- |
| An information read should make the next decision cheaper. | Jira read evidence contained only resource ID `100` while the Goal named `STR-4366`. The saved model responses show repeated searches for the connection between them. Comments and history now carry Jira's checked issue ID and issue key. Active Goal assessment starts with the supplied originals and names a consequential missing fact before searching. A settled read-only job can go from a current unmet Goal assessment to the next decision without the separate causal evaluation that invalidated the assessment. Issued evaluations still replay, and interventions retain causal evaluation. | [Native assessment and prompt tests](../../artifacts/goal-work-deep-repair-20261118/assessment-final.xml) show one assessment-stage call where the prior path needed three. They also exercise continued work and independent closure with new business evidence. |
| Authority must cover each external request in a multi-request action. | Read adapters already asked the dispatcher to check current authority, but it supplied an inert callback. The Jira identity lookup made the exposure reproducible. Read and write adapters now receive the same current-authority check when they request it. Jira uses the check between the scoped issue lookup and the page request. The lookup adds one bounded network request per comments or history page using Jira's [Get issue](https://developer.atlassian.com/cloud/jira/platform/rest/v3/api-group-issues/#api-rest-api-3-issue-issueidorkey-get) alongside [Get comments](https://developer.atlassian.com/cloud/jira/platform/rest/v3/api-group-issue-comments/#api-rest-api-3-issue-issueidorkey-comment-get). | [Failing revocation reproduction](../../artifacts/goal-work-deep-repair-20261118/read-scope-red.xml), [passing authority, identity, and recovery tests](../../artifacts/goal-work-deep-repair-20261118/read-scope-green.xml), and [Slack, MCP, and HTTP adapter tests](../../artifacts/goal-work-deep-repair-20261118/adapter-regression.xml). Revocation after identity yields zero page requests. Restored authority permits the read. |
| A known budget denial should be visible on the same assignment. | The preview host used a generic error for its deterministic contact or request-size limits. The Work worker also swallowed a typed denial during execution. The host now raises the native denial before contact, and the scheduler records it against the exact active Goal intervention. Human pause has priority. Existing connection failure and uncertain usage accounting still apply. | [Host and native execution tests](../../artifacts/goal-work-deep-repair-20261118/host-route-green.xml) exercise physical call, prompt and token limits. [Signed original Work route tests](../../artifacts/goal-work-deep-repair-20261118/original-link.xml) cover selection, execution, the pause race, and independent readback after exact approval. |
| A compact Work snapshot should never cause the same command to run again. | The older controller saw ten inline bodies for thirteen saved results. It now uses the issued result index to identify the completed step. The runner identifies the duplicate by its command and stops if the same refusal repeats after feedback. The original result remains available for explicit resume. | [Projection trace](../../artifacts/goal-work-deep-repair-20261118/legacy-captured.jsonl) and [compatibility and native recovery tests](../../artifacts/goal-work-deep-repair-20261118/retry-green.xml) prove continued work after reading saved results, including verified Goal closure on the retained compatibility path. |

The earlier tests proved paginated contents, the ordinary pursuit allowance,
and duplicate rejection as individual behaviors. The regressions now exercise
what the next stage actually receives after evidence publication, host denial
during a Work tick, projection truncation, and revocation between requests.

The earlier capped Alpen assignment and focused verified assignment are still
served by their original local previews. The [read-only comparison](../../artifacts/goal-work-deep-repair-20261118/holds-read-only.json)
matched all previously named native holds and retained host ledgers. The repair
was exercised through native routes with controlled model decisions and simulated
providers. The earlier live responses were inspected as evidence. The repaired
path's real-model call count and production behavior remain unmeasured.

## 2026-11-19 follow-up on the capped Alpen assignment

The original STR-4366 Work assignment received one fresh, 45-minute admission.
Its saved Slack reply and continuation audit, the original Goal version, and
the earlier 30 settled provider calls were retained. The model stopped after
four new calls because the old Jira read carried only the numeric issue ID.
A scoped refresh produced the verified issue key and an empty comments page.
Submitting the actual result through the existing evidence handoff resumed the
same admission.

The next stop exposed a second missing contract. The page verifier proved
pagination completeness, so the authoring model declined to promise an exact
match. The Jira reader now supports an exact, issue-scoped read by comment ID.
It returns `verified=true` only if the saved body matches the expected text.
The two Jira write bindings expose the confirmed text as a typed output beside
the ID. The simulated host offered a trusted exact-match profile. A second
evidence handoff attached the installed verifier's current metadata and resumed
the existing admission under the same deadline. Neither handoff supplied a
draft or an approval.

The controlled gate tested exact confirmation, refusal of changed text,
ordinary pagination, and the signed approval-to-closure route. GPT-6.2 Sol then
authored a workflow that passed the confirmed ID and text into a separate
readback. A signed simulated reviewer approved the exact comment, Jira saved
it once as comment 800, and the independently verified result supported
canonical Goal closure. Safari displayed Goal achieved and Verified result on
the original Work link. Total new usage was 17 of 24 model calls and six of 16
tool calls, including the operator's scoped read. The admission finished in
25 minutes and 36 seconds. All new model calls settled and every compared prior
usage hold matched. This proves a bounded recovery with two operator handoffs.
Unaided recovery from the older result and production permissions remain open.
[Run receipt](../../artifacts/alpen-str4366-fresh-window-20261119/verified-window/result.json),
[exact verifier gate](../../artifacts/alpen-str4366-fresh-window-20261119/exact-verifier-green.xml),
[compatibility tests](../../artifacts/alpen-str4366-fresh-window-20261119/exact-verifier-compatibility.xml).
