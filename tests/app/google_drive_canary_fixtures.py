"""Provider-shaped disabled Drive body-probe responses (no custody claims)."""

import json


def response(payload):
    return 200, {}, json.dumps(payload, sort_keys=True).encode()


def metadata(*, family="doc", root="shared_b", parent=None):
    value = {
        "kind": "drive#file",
        "id": "doc_1",
        "name": "Supported sample",
        "mimeType": "application/vnd.google-apps.document"
        if family == "doc"
        else "application/vnd.google-apps.spreadsheet",
        "createdTime": "2026-11-01T00:00:00Z",
        "modifiedTime": "2026-11-07T00:00:00Z",
        "trashed": False,
        "parents": [parent or root],
    }
    if root == "shared_b":
        value["driveId"] = root
    return value


def body(*, family="doc"):
    if family == "doc":
        return {
            "documentId": "doc_1",
            "title": "Supported sample",
            "tabs": [
                {
                    "tabProperties": {"tabId": "tab1"},
                    "documentTab": {
                        "body": {
                            "content": [
                                {
                                    "startIndex": 1,
                                    "endIndex": 6,
                                    "paragraph": {"elements": [{"textRun": {"content": "Body\n"}}]},
                                }
                            ]
                        }
                    },
                }
            ],
        }
    return {
        "spreadsheetId": "doc_1",
        "properties": {"title": "Supported sample", "locale": "en_US", "timeZone": "UTC"},
        "sheets": [
            {
                "properties": {"sheetId": 0, "title": "Sheet1", "index": 0},
                "data": [
                    {
                        "rowData": [
                            {
                                "values": [
                                    {
                                        "formattedValue": "Body",
                                        "effectiveValue": {"stringValue": "Body"},
                                    }
                                ]
                            }
                        ],
                    }
                ],
            }
        ],
    }


def permissions():
    return response(
        {
            "kind": "drive#permissionList",
            "permissions": [
                {
                    "id": "permission-alice",
                    "type": "user",
                    "role": "reader",
                    "emailAddress": "alice@example.com",
                    "deleted": False,
                }
            ],
        }
    )


def probe_responses(*, family="doc", root="shared_b", failure=None):
    before = metadata(family=family, root=root)
    result = [response({"files": [before]}), permissions(), response(before)]
    result.append(failure if failure is not None else response(body(family=family)))
    if failure is None:
        result += [response(before), permissions()]
    return result
