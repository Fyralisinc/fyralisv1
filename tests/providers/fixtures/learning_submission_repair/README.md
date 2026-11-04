# Captured submission wire regression

Source: `artifacts/unified-learning-g0/tool-failure-investigation/20260912T000938Z/tool-events.json`.
Source SHA-256: `8e5eb935ed582c238de1a90b199f13edd3dd9f3092ad1136e480e35ca35d0c9c`.

These are three synthetic qualification submissions: the first malformed envelope, the first placeholder carrying a dimension, and the final accepted-shape submission. Argument bytes/values are preserved structurally; original ordering is preserved. The data concerns generated Atlas/Beacon/Comet release fixtures, not real company records.

Sanitization/minimization: omitted four unused attempts, event/session IDs, server metadata, tool error objects and successful tool content. Retained only the first three lines of the first SDK validation error for the progress-projection regression. No runtime credentials or environment values are included. The original artifact remains untouched. Tests consume this tracked fixture without depending on local artifacts.
