from __future__ import annotations

import json
from types import SimpleNamespace

from fyralis.app.source_onboarding_admin_http import SourceOnboardingAdminHttpResponse
from fyralis.app.source_onboarding_aws_http import (
    AwsSourceOnboardingHttpApp,
    aws_cloudformation_template_v1,
)


def test_aws_cloudformation_template_binds_exact_fyralis_authority() -> None:
    template = json.loads(
        aws_cloudformation_template_v1(
            workload_principal_arn="arn:aws:iam::210987654321:role/FyralisWorkload",
            external_id="01234567-89ab-cdef-0123-456789abcdef",
            role_name="FyralisReadOnly",
        )
    )
    properties = template["Resources"]["FyralisReadOnlyRole"]["Properties"]
    trust = properties["AssumeRolePolicyDocument"]["Statement"]
    permissions = properties["Policies"][0]["PolicyDocument"]["Statement"]

    assert properties["RoleName"] == "FyralisReadOnly"
    # CloudFormation IAM role schema requires at least one hour; this is not
    # the shorter DurationSeconds requested by the existing STS client.
    assert properties["MaxSessionDuration"] == 3600
    assert trust == [
        {
            "Effect": "Allow",
            "Principal": {"AWS": "arn:aws:iam::210987654321:role/FyralisWorkload"},
            "Action": "sts:AssumeRole",
            "Condition": {
                "StringEquals": {"sts:ExternalId": "01234567-89ab-cdef-0123-456789abcdef"}
            },
        }
    ]
    assert permissions == [
        {
            "Effect": "Allow",
            "Action": ["ec2:DescribeRegions", "tag:GetResources"],
            "Resource": "*",
        }
    ]
    assert "AccessKey" not in json.dumps(template)
    assert template["Outputs"]["RoleArn"] == {
        "Value": {"Fn::GetAtt": ["FyralisReadOnlyRole", "Arn"]}
    }


def test_aws_setup_serves_customer_specific_template_without_caching() -> None:
    common = SimpleNamespace(
        allows_unauthenticated=lambda method, path: (method, path) == ("GET", "/health"),
        handle=lambda *_args, **_kwargs: SourceOnboardingAdminHttpResponse(
            418, {"Content-Type": "text/plain"}, b"delegated"
        ),
    )
    app = AwsSourceOnboardingHttpApp(
        common,
        workload_principal_arn="arn:aws:iam::210987654321:role/FyralisWorkload",
        external_id="01234567-89ab-cdef-0123-456789abcdef",
        role_name="FyralisReadOnly",
    )

    response = app.handle("GET", "/cloudformation-template.json", {}, b"", csrf_token="csrf")
    assert response.status == 200
    assert response.headers == {
        "Cache-Control": "no-store",
        "Content-Type": "application/json",
        "Content-Disposition": 'attachment; filename="fyralis-aws-readonly-role.json"',
    }
    assert json.loads(response.body)["Resources"]["FyralisReadOnlyRole"]
    assert app.allows_unauthenticated("GET", "/health")
    assert app.handle("GET", "/", {}, b"", csrf_token="csrf").body == b"delegated"
