# Learning snapshot time alignment

The Rook worker selected committed State through sequence91 while its independent demo clock still
read July24. Three discovery-selected entries were formed July28; hypothesis loading rejected them.

Smallest repair: claim the latest formation time alongside the observed watermark, under the
existing frontier lock. Advance the new job snapshot frozen_at to at least that time, preserving
all canonical sequence bounds. Persist that aligned snapshot once; restart uses it unchanged.
Discovery remains bounded by the same observed watermark. No mutable caller clock is changed.

Lifecycle: modify application Learning claim, add database regression tests, update learning records.
No public contracts, schemas, migrations, provider prompts, cadence, publication safeguards or
configuration defaults change. Supersede only reliance on a potentially lagging worker clock for
new job snapshots. Preserve all historical jobs, seeds and failed receipts. No compatibility flag.
Apply the independent worker from this isolated checkout; keep ongoing ingestion bytes untouched.
