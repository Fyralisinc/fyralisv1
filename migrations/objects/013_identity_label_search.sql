-- Candidate retrieval only: lexical overlap never establishes identity.
CREATE INDEX objects_identity_label_search_idx
    ON objects.objects USING gin (to_tsvector('simple', normalized_name));
CREATE INDEX object_aliases_identity_label_search_idx
    ON objects.object_aliases USING gin (to_tsvector('simple', normalized_alias));
