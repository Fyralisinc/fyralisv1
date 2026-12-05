"""The packaged Collections receipt must cover both signed journeys."""

from xml.etree import ElementTree as ET

import pytest

from tests.support.staff_workflow_freeze import INDEXES, _passing_junit


def test_collections_freeze_requires_two_passing_individually_bound_journeys(tmp_path):
    suite = ET.Element("testsuite")
    path = tmp_path / "collections.xml"
    bindings = dict.fromkeys(INDEXES, "this-build")
    evidence = (
        "independent_qualification",
        "published_method",
        "case_id",
        "source_revisions",
        "reconciliation",
        "signed_corrections",
    )
    for name in (
        "test_collections_from_signed_ask_with_two_way_staff_replies",
        "test_collections_reviews_each_installment_through_posting_and_reversal",
    ):
        case = ET.SubElement(
            suite, "testcase", name=name, classname="tests.product.test_staff_taught_collections"
        )
        properties = ET.SubElement(case, "properties")
        for key, value in {**bindings, **dict.fromkeys(evidence, "recorded")}.items():
            ET.SubElement(properties, "property", name=key, value=value)

    ET.ElementTree(suite).write(path)
    _passing_junit(path)
    _passing_junit(path, bindings=bindings)

    single, installments = suite.findall("testcase")
    release = single.find("properties/property[@name='release_sha256']")
    assert release is not None
    release.set("value", "foreign-build")
    ET.ElementTree(suite).write(path)
    with pytest.raises(ValueError, match="not bound"):
        _passing_junit(path, bindings=bindings)

    ET.SubElement(installments, "skipped")
    ET.ElementTree(suite).write(path)
    with pytest.raises(ValueError, match="passing native signed Collections"):
        _passing_junit(path)

    suite.remove(installments)
    ET.ElementTree(suite).write(path)
    with pytest.raises(ValueError, match="both native signed Collections journeys"):
        _passing_junit(path)
