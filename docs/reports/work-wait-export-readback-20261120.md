# RC-638 export Goal closure

The [original Work link](http://127.0.0.1:54692/?view=work&work=goal-pursuit%3Aa64b90025c468ee674fc891e3dca4eca88ffcee0dea278372034fefda03fa81e)
shows **Goal achieved**. The canonical closure cites both the previously
verified Drive export of revision `rev-7` and the independent Jira read.

| Requirement | Affected path and executed proof |
| --- | --- |
| Continue the original assignment with a fresh, bounded window | The native control route retired the exhausted wait. The native restart issued a successor under the same assignment and inherited the saved Work. The old run remains accessible in Work history, with its original allowance intact. |
| Independently verify the exact saved Jira comment | The successor had one tool slot and a single admitted tool, `jira.comments.read`. The simulated provider served only the persisted issue and comment. The connector verified comment `800` on RC-638 against the exact approved text, “Receiving schedule: Thursday 14:00 UTC.” The simulator recorded two HTTP GETs within the one tool invocation and zero writes. The earlier export was reused. |
| Verify canonical closure on the original Work link | GPT‑6.2 Sol used nine known model contacts. The canonical Goal journal recorded closure as achieved and cited both receipts. Signed HTTP readback showed the original Work identity, the earlier run, the committed approval, and the one verified read. |
| Preserve holds | The read-only audit matched the original allowance and approval and action journals, 75 other pursuits including nine unknown-usage holds and one paused pursuit, and the six pinned receipts for the first Slack Ask reservation. |

The continuation used medium reasoning with a ceiling of ten physical contacts,
1.6 million input tokens, 1.6 MB of input, and eight minutes. The original Jira
publication remains the sole publication. All calls used the isolated test fixture
and loopback Jira. No application code or production accounts changed.

The initial post-run catalog comparison included a transient database that pytest
retired. The second, read-only comparison matched every retained database and
confirmed the retired fixture had zero pursuits or holds. A separate source-arrival
regression test failed at a manual replan after the pursuit had already woken.
The fresh-restart test passed and the actual RC-638 continuation used the restart
route.

[Result and canonical evidence](../../artifacts/work-wait-export-readback-20261120/result.json) ·
[Signed Work readback](../../artifacts/work-wait-export-readback-20261120/signed-reopen.json) ·
[Browser readback](../../artifacts/work-wait-export-readback-20261120/browser-reopen.json) ·
[Jira request log](../../artifacts/work-wait-export-readback-20261120/simulator.json) ·
[Hold comparison](../../artifacts/work-wait-export-readback-20261120/preservation.json)
