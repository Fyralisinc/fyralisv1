# Final integration challenge and disposition

Independent product-model reviewer inspected final05,08 and `evidence/findings.json` against the earlier challenged source/evidence. This was read-only: no new application checks, browser actions or production edits.

## Material correction

The initial08 draft said the prototype/Ask/Request/operator responsive labels represented applied viewports. The reviewer checked both each JSON's actual `layout.viewport` and JPEG dimensions. Native Goal/Work/source captures match their labels; all prototype matrix captures are1280×720, all Ask captures1440×900, all Requests captures375×900 and the operator copy1280×720. Fourteen of34 intended-width labels are therefore repeated captures, not evidence of the requested breakpoint.

**Disposition: corrected.** The final coverage report, rollup and manifest record actual dimensions. Filenames remain unchanged to preserve primary evidence. Only20 matrix labels match actual widths, representing17 native Goal/Work/source checks and one matching label in each prototype/Ask/Request set. No phone Ask/prototype/operator or desktop Request qualification is claimed from the mislabeled repeats. Hypothesized cause is viewport application to the active tab while capturing a different retained tab; that browser-tool mechanism was not separately proved.

This correction is an audit failure, not a production layout defect. It does not invalidate the screenshots at their actual sizes or the separately reproduced behavioral findings. No horizontal overflow was recorded at those actual sizes; other geometry/physical-device behavior remains unverified.

## Findings challenge

No other material contradiction was found in the final05 register or findings JSON. The reviewer confirmed final severity counts, source/simulation limits and withdrawn claims. UX-12 is Medium in the final adjudication despite the accessibility specialist's preliminaryHigh; actual label/name mismatch is confirmed, speech task failure is not. UX-22 includes the required answer→Home→Company updates prelude and the no-banner direct-path negative control.

The primary additionally checked that S46 contains `axe:null` and E31 contains E30's earlier Work-scan timestamp. These attempted shortcuts are not new successful Ask/Request scans. The manifest retains their original evidence plus explicit corrections; final08 and README do not count them as passes.

Coverage inventory, graph integrity and source preservation are documentation checks. They do not prove all transitions work. [Final coverage](../08-coverage-confidence-report.md) and [validation receipt](../evidence/final-validation.json) govern the final claims.
