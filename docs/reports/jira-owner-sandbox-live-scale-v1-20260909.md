# Jira owner-sandbox live-scale qualification — 2026-09-09

## Claim

The explicitly authorized, read-only `ATL`/`OPS` owner-sandbox snapshot passed Jira Cloud capture,
V2 normalization, canonical Evidence import, exact Project/issue grounding, fail-closed Think
preflight, and one provider-free State-only batch. This is live-provider scale evidence for the
temporary trial lane. It is not customer-data, live-model, continuous-sync, recovery, access-
overlay, OAuth, deployment, or production-readiness evidence.

Sarthak Sharma, requesting project/change owner, authorized local capture of only Jira Project IDs
`10002` (`OPS`) and `10003` (`ATL`). The authorization excluded model egress and live Think. No
provider write was performed by Fyralis.

## Exact result

| Boundary | Result |
| --- | --- |
| Sealed provider resources | 1,023 |
| Raw objects / request receipts | 1,035 / 1,035 |
| Normalized observations | 11,301 |
| Issues / comments | 1,020 / 10,281 |
| Skips / truncations | 0 / 0 |
| Canonical Evidence | 11,301 |
| Objects | 1,023: 2 Project, 1,020 issue-kind `other`, 1 Person |
| Exact bindings | 23,623: 11,301 Project, 11,301 issue, 1,021 actor |
| Initial pending routes | 11,301 |
| Frozen batches | 1,131: 1,130 width-10 and one width-1 tail |
| Largest mandatory context | 24,943 characters |
| Provider-free batch | 1 completed; 10 routes published; 11,291 pending |
| Model/State effects | 0 external calls; 0 State effects |

The first preflight attempt used the conservative 20,000-character bootstrap default and stopped
before receipt creation because batch 1,031 required 24,943 characters. A tests-first CLI repair
exposed the existing typed bootstrap bound explicitly. The passing receipt records a reviewed
25,000-character value; the default remains 20,000 and no runtime/model contract was widened.

The complete frozen plan has a worst-case ceiling of 5,655 physical calls and 84,825,000 estimated
input tokens at the selected 60,000 rendered-prompt ceiling. Those are conservative ceilings, not
actual usage. They make a full paid drain inappropriate without separate content-egress and spend
approval.

## Content-free evidence

| Artifact | SHA-256 |
| --- | --- |
| Capture manifest | `d39300a614f65dee032b3e5b4b2df82d87965eed7c8fd30736a92992b1eb80ce` |
| Normalized spool manifest | `4b26f7c6aa1ed87ede8665d727fa029aef6585a5107d3beaa1ce09c677fe2a20` |
| Normalized spool | `6fe492c13f10adde636ba355abb9750ba5fdf76c105b04d618172b10c5f025dd` |
| Canonical import receipt | `84f00f1ade60ef1d53442bc8068c4bb1155942d49fa3d40ecadfa658532897bd` |
| Think preflight receipt | `2a6784e45065ab3df534e346cc8fabc7efba4a8b492ff8274d8a7457b4ac320c` |
| One-batch scripted receipt | `674e80d314487aed7f573ebbd737463ab0bf7e92a22bb23188be4ea19401a593` |

Protected payload-bearing artifacts remain outside the repository under
`/home/sarthak/fyralis-jira-trial/` with private permissions. Credentials and payload text were not
written to diagnostics, receipts, this report, or command arguments.

## Limits and follow-up

- Canonical import plus exact grounding took roughly 49 minutes from sealed spool to receipt on
  this local machine. Evidence append completed materially earlier; per-observation grounding
  writes were the observed bottleneck. This is correctness/scale evidence, not a production
  throughput SLO.
- Only one provider-free batch ran. The remaining 1,130 frozen batches were deliberately not
  drained because one batch proves wiring and a complete drain adds substantial local time without
  proving model quality.
- No issue mutation, move, deletion, permission narrowing, installation-generation change, or
  restart-from-partial live-provider probe ran on this snapshot. Provider-free tests cover those
  applicable contracts; live qualification remains separate.
- No customer site, customer credential, real model, production data plane, access overlay,
  readiness promotion, deployment, or recovery system was exercised.

