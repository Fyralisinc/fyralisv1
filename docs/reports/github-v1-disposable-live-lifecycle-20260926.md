# GitHub V1 disposable live lifecycle — 2026-09-26

## Claim

One private synthetic Repository under `Fyralisinc` passed the bounded live GitHub acquisition and
canonical refresh lifecycle. This proves current GitHub Cloud behavior for the exact selected
Repository and read-only App profile used here. It is not customer, deployment or production
qualification.

Repository identity:

```text
Fyralisinc/fyralis-github-lifecycle-1790404384
repository_id=1388686974
app_installation_id=162190117
```

## Provider lifecycle

The initial corpus contained one open issue, 101 issue comments, one open pull request and one pull
review. The App-only capture crossed the real 100-item comment page boundary and sealed 107
normalized envelopes. The default branch was complete and untruncated.

The authorized synthetic mutation deleted one comment, added two comments, revised and closed the
issue and pull request, and advanced the default branch. Incremental refresh used the exact prior
capture-start cursor and sealed 108 normalized envelopes. The comment stream remained multi-page;
absence of the deleted comment supplied no deletion cause or tombstone.

Removing only this Repository from the selected App installation made acquisition fail safely with
exit 78 before a provider read. Restoring it permitted another bounded read. That restored read
sealed zero work envelopes, correctly reflecting no open or newly changed work.

## Live defect and correction

The first canonical refresh stopped safely on its first unchanged recaptured record. Canonical
Evidence/route identity matched, but the new capture's raw recovery pointer differed from the first
capture and exact work comparison quarantined it. The failed initial import receipt is retained.

DEC-348 corrects that boundary: one grounding work item preserves its first recovery pointer while
each normalized delivery preserves its own raw lineage. All semantic, source-authority, access,
claim and route fields remain exact. The fresh rerun produced:

```text
canonical Evidence                 113
source items                       109
assimilation routes                109
reconciliation routes                4
ready routes                       113
work heads with two revisions        4
deleted comment preserved            yes
invented deletion tombstone          no
```

## Protected evidence

Artifacts are mode `0600` under `/home/sarthak/fyralis-github-lifecycle/`:

```text
initial qualification       b452497fcc242159b0f23c5c4f839e679e8aa756541039c74f56a4d73af2521e
refresh qualification       d05948a969052bccabf129ba7e814dcc519aee6b02e873b60ea8ef4df8b3b097
restored no-op qualification 834995fa1fe45eaa4c7711887c0d5e286ad5ce83edff94b2c500660258e4b1d5
initial canonical import     21fa472464577b15f4b9c357a2f67d595d539fc22fe73982ad6c54853a793814
refresh canonical import     93c35f950db65ac2c34a6464a010b70c479134581f5ee82d35383da838af2927
canonical result             5ccfcb06a5984ef9861755c49959267687e12c5bcb641ad544d4f06954418eca
```

The credential is not present in any receipt or Repository file. No model call, Think activation,
customer content or production deployment occurred.

## Remaining boundary and cleanup

The zero-work receipt exposes a local product gap: code-only/default-branch refresh cannot yet pass
the positive-work composition contract. TODO-20260926-092 owns the smallest correction and one live
code-only rerun. Installation replacement also remains unqualified because the existing App serves
another Repository and must not be uninstalled for this test.

After the zero-work boundary, App access will be removed again and the project/change owner will
delete the exact Repository because the deliberately scoped token lacks `delete_repo`.
