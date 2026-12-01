-- Unsent quoted context is private writing, separate from issued evidence/requests.
ALTER TABLE product_private.ask_threads ADD COLUMN draft_context jsonb;
