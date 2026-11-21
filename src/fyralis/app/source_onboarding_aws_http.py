"""Guided AWS BYOC role creation with an exact generated CloudFormation template."""

from __future__ import annotations

import json
from collections.abc import Mapping

from fyralis.app.source_onboarding_admin_http import SourceOnboardingAdminHttpResponse
from fyralis.app.source_onboarding_machine_http import MachineCredentialSourceOnboardingHttpApp


def aws_cloudformation_template_v1(
    *, workload_principal_arn: str, external_id: str, role_name: str
) -> bytes:
    value = {
        "AWSTemplateFormatVersion": "2010-09-09",
        "Description": "Fyralis read-only tagged-resource ingestion role",
        "Resources": {
            "FyralisReadOnlyRole": {
                "Type": "AWS::IAM::Role",
                "Properties": {
                    "RoleName": role_name,
                    "MaxSessionDuration": 3600,
                    "AssumeRolePolicyDocument": {
                        "Version": "2012-10-17",
                        "Statement": [
                            {
                                "Effect": "Allow",
                                "Principal": {"AWS": workload_principal_arn},
                                "Action": "sts:AssumeRole",
                                "Condition": {"StringEquals": {"sts:ExternalId": external_id}},
                            }
                        ],
                    },
                    "Policies": [
                        {
                            "PolicyName": "FyralisReadTaggedResources",
                            "PolicyDocument": {
                                "Version": "2012-10-17",
                                "Statement": [
                                    {
                                        "Effect": "Allow",
                                        "Action": [
                                            "ec2:DescribeRegions",
                                            "tag:GetResources",
                                        ],
                                        "Resource": "*",
                                    }
                                ],
                            },
                        }
                    ],
                },
            }
        },
        "Outputs": {
            "RoleArn": {"Value": {"Fn::GetAtt": ["FyralisReadOnlyRole", "Arn"]}}
        },
    }
    return json.dumps(value, sort_keys=True, separators=(",", ":")).encode()


class AwsSourceOnboardingHttpApp:
    def __init__(
        self,
        common: MachineCredentialSourceOnboardingHttpApp,
        *,
        workload_principal_arn: str,
        external_id: str,
        role_name: str,
    ) -> None:
        self._common = common
        self._template = aws_cloudformation_template_v1(
            workload_principal_arn=workload_principal_arn,
            external_id=external_id,
            role_name=role_name,
        )

    def allows_unauthenticated(self, method: str, path: str) -> bool:
        return self._common.allows_unauthenticated(method, path)

    def handle(
        self,
        method: str,
        path: str,
        headers: Mapping[str, str],
        body: bytes,
        *,
        csrf_token: str,
    ) -> SourceOnboardingAdminHttpResponse:
        if method == "GET" and path == "/cloudformation-template.json":
            return SourceOnboardingAdminHttpResponse(
                status=200,
                headers={
                    "Cache-Control": "no-store",
                    "Content-Type": "application/json",
                    "Content-Disposition": (
                        'attachment; filename="fyralis-aws-readonly-role.json"'
                    ),
                },
                body=self._template,
            )
        return self._common.handle(
            method, path, headers, body, csrf_token=csrf_token
        )


__all__ = ["AwsSourceOnboardingHttpApp", "aws_cloudformation_template_v1"]
