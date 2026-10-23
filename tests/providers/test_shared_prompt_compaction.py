import jsonschema

from fyralis.providers.codex_cli import _schema_without_titles


def test_schema_titles_removed_without_changing_required_property_named_title():
    schema = {
        "type": "object",
        "title": "Example",
        "required": ["title"],
        "properties": {"title": {"type": "string", "title": "Field", "minLength": 2}},
        "additionalProperties": False,
    }
    compact = _schema_without_titles(schema)
    assert "title" not in compact and "title" in compact["properties"]
    for instance in ({"title": "ok"}, {}, {"title": "x"}, {"title": "ok", "extra": 1}):
        assert jsonschema.Draft202012Validator(schema).is_valid(
            instance
        ) == jsonschema.Draft202012Validator(compact).is_valid(instance)


def test_search_direct_passage_is_exact_and_support_ready():
    from fyralis.providers.evidence_navigation import EvidenceNavigation

    text = "Background.\n\n" * 200 + "Operator plan is not approved.\n\nMore context follows."
    record = {"handle": "E1", "content": text}
    nav = EvidenceNavigation({"evidence": []}, lambda: {"evidence": [record]})
    nav.questions = ("Operator approved",)
    result = nav.project({"evidence": {"upsert": [record]}}, include_passages=True)
    read = result["source_reads"][0]
    assert read["passages"][0]["text"] == text[read["start"] : read["end"]]
    assert "not approved" in read["passages"][0]["text"]
    assert not nav.validate({"basis": ["E1"]})
    assert nav.receipts
