# Cleanup UI verification — 2026-09-16

Temporary server on localhost:8797 used the retained Rook clone in read-only mode, with no live
question receipts configured. Existing preview on port 8791 was not changed.

- Projects navigation loaded Harbor and other projects.
- Selecting July 15 displayed the historical date and 67 source records.
- Harbor opened with three tracked questions; expanding a question exposed its citations.
- The Notion citation opened “Harbor: Juniper shadow pilot, working agreement,” July 1 revision 1,
  with original wording and source locator.
- Ask panel stated that live questions were unavailable and disabled its submit button.
- Temporary browser and server closed after checks; no provider call or company-data write.

Portable CompanyView scope-isolation and six HTTP checks also pass. These checks verify UI/read
integration, not current live-model quality or production operation.
