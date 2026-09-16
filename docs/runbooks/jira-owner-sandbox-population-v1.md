# Jira owner-sandbox population guide

Use this guide only for the disposable Fyralis Jira trial site and sanitized generated data.
It does not authorize reading a customer site, running a live model, or treating the Jira path as
production-ready.

## Fixed trial scope

| Jira site | Space | Key |
| --- | --- | --- |
| `https://sarthaaksharma.atlassian.net` | Atlas Engineerings | `ATL` |
| `https://sarthaaksharma.atlassian.net` | Atlas Operations | `OPS` |

The generated CSVs intentionally contain no people, email addresses, credentials, attachments,
historical timestamps, statuses, or custom fields. Jira may attribute imported comments to the
importing account or show them as anonymous, depending on the importer. Add the manual comment in
the verification checklist so the live capture definitely exercises one real Jira actor.

## 1. Generate the files

From the repository root:

```bash
PYTHONPATH=src:. .venv/bin/python scripts/generate_jira_trial_population.py \
  --output-directory /home/sarthak/fyralis-jira-trial/population
```

This creates:

- `jira-canary-atl.csv`: 10 issues and 30 comments;
- `jira-canary-ops.csv`: 10 issues and 30 comments;
- `jira-load-atl.csv`: 500 issues and 5,110 comments;
- `jira-load-ops.csv`: 500 issues and 5,110 comments; and
- `manifest.json`: exact sizes, counts, and SHA-256 digests.

The first load issue in each space has 120 comments to force the live Jira client across a comment
pagination boundary. It also has an 18,000-character multiline description. The remaining records
contain shorter, coherent status, dependency, risk, decision, and metric observations for model
testing.

## 2. Import only the canary first

You must be a Jira site or organization administrator for the existing-space administrator import.
In Jira:

1. Open **Settings**, then **System**.
2. Open **External system import** and choose **CSV**.
3. Select the existing `Atlas Engineerings` (`ATL`) space.
4. Upload `jira-canary-atl.csv`.
5. Map the columns exactly:

   | CSV column | Jira field |
   | --- | --- |
   | `Summary` | Summary |
   | `Description` | Description |
   | `Work Type` | Work type (map `Task` to Task and `Bug` to Bug) |
   | both `Labels` columns | Labels |
   | aggregated repeated `Comment Body` columns | Comment body / Comment |

6. Do not map any field to assignee, reporter, creator, or a user field.
7. Review the migration summary, begin the import, and download the import log if Jira offers it.
8. Repeat for `Atlas Operations` (`OPS`) with `jira-canary-ops.csv`.

Jira may display the repeated comment columns as one aggregated CSV field. That is expected; map
the aggregate to the Jira comment field. If Jira does not offer a comment field, stop before import
and retain a screenshot—the chosen importer is not compatible with the required canary shape.

## 3. Verify the canary before the load

In each space, filter by label `fyralis-canary` and confirm:

- exactly 10 imported issues are visible;
- summaries, multiline descriptions, labels, and Unicode render correctly;
- the first issue has 3 comments; and
- no synthetic user was invited or created.

Then add one ordinary manual comment to the first `ATL` canary issue:

```text
Manual actor canary: Atlas engineering reviewed the authorization dependency and approved the
next synthetic validation checkpoint.
```

Do not import the load files until this canary is correct. A partial or failed import must be
diagnosed from Jira's import log before retrying; blindly retrying can create duplicates.

## 4. Import the load

Use the same mappings and import `jira-load-atl.csv` into `ATL`, then `jira-load-ops.csv` into
`OPS`. Atlassian recommends splitting large imports and reports that 1,500 issues can take about an
hour depending on the site and data, so these two 500-issue files should remain separate. Importing
them sequentially also makes failures attributable to one space.

After both imports, filter by `fyralis-load` and verify 500 issues in each space. Open the first load
issue in each space and confirm that it has 120 comments and a long description. Retain the two
import completion reports; they are provider-side test evidence, not Fyralis production proof.

## 5. Preserve mutation cases for after the first Fyralis capture

Do not make these changes yet. After the first sealed live capture, the operator will ask you to:

1. edit the first `ATL` canary issue's summary and description;
2. add another manual comment;
3. transition one canary issue to another available status; and
4. move one different `ATL` canary issue to `OPS` using Jira's normal move operation.

That second snapshot will test revision handling, a new comment, and mutable issue keys while Jira's
immutable issue ID remains authoritative. A `403`, `404`, or missing item will never be guessed to
mean deletion.

## References

- [Atlassian: import work into an existing Jira space](https://support.atlassian.com/jira-software-cloud/docs/import-issues-into-an-existing-space-in-jira-using-csv/)
- [Atlassian: CSV format and comment fields](https://support.atlassian.com/jira-cloud-administration/docs/import-data-from-a-csv-file/)
