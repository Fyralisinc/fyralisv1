from __future__ import annotations

from dataclasses import dataclass

from pydantic import JsonValue

from .types import AwsScopeV2


@dataclass(frozen=True)
class AwsReadOperationV2:
    service_name: str
    operation_name: str
    params: dict[str, JsonValue]


@dataclass(frozen=True)
class AwsCollectorV2:
    collector_id: str
    scope: AwsScopeV2
    operations: tuple[AwsReadOperationV2, ...]


def _operation(
    service_name: str,
    operation_name: str,
    params: dict[str, JsonValue] | None = None,
) -> AwsReadOperationV2:
    return AwsReadOperationV2(service_name, operation_name, params or {})


AWS_COLLECTORS = (
    AwsCollectorV2(
        "global-governance",
        AwsScopeV2.GLOBAL,
        (
            _operation("iam", "GetAccountSummary"),
            _operation("iam", "GetAccountAuthorizationDetails"),
            _operation("iam", "ListAccountAliases"),
            _operation("iam", "ListSAMLProviders"),
            _operation("iam", "ListOpenIDConnectProviders"),
            _operation("iam", "ListVirtualMFADevices", {"AssignmentStatus": "Any"}),
            _operation("organizations", "DescribeOrganization"),
            _operation("organizations", "ListAccounts"),
            _operation("organizations", "ListRoots"),
            _operation("organizations", "ListPolicies", {"Filter": "SERVICE_CONTROL_POLICY"}),
            _operation("organizations", "ListAWSServiceAccessForOrganization"),
            _operation("organizations", "ListDelegatedAdministrators"),
        ),
    ),
    AwsCollectorV2(
        "global-edge-storage",
        AwsScopeV2.GLOBAL,
        (
            _operation("s3", "ListBuckets"),
            _operation("route53", "ListHostedZones"),
            _operation("route53", "ListHealthChecks"),
            _operation("cloudfront", "ListDistributions"),
            _operation("cloudfront", "ListFunctions"),
            _operation("cloudfront", "ListKeyGroups"),
            _operation("cloudfront", "ListOriginAccessControls"),
        ),
    ),
    AwsCollectorV2(
        "global-cost",
        AwsScopeV2.GLOBAL,
        (
            _operation(
                "ce",
                "GetCostAndUsage",
                {
                    "TimePeriod": {"Start": "$START_400_DAYS", "End": "$TODAY"},
                    "Granularity": "MONTHLY",
                    "Metrics": ["UnblendedCost", "UsageQuantity"],
                },
            ),
            _operation(
                "ce",
                "GetDimensionValues",
                {
                    "TimePeriod": {"Start": "$START_400_DAYS", "End": "$TODAY"},
                    "Dimension": "SERVICE",
                    "Context": "COST_AND_USAGE",
                },
            ),
            _operation("budgets", "DescribeBudgets", {"AccountId": "$ACCOUNT_ID"}),
            _operation("cur", "DescribeReportDefinitions"),
        ),
    ),
    AwsCollectorV2(
        "regional-inventory",
        AwsScopeV2.REGIONAL,
        (
            _operation("resourcegroupstaggingapi", "GetResources"),
            _operation("resource-explorer-2", "ListViews"),
            _operation("config", "SelectResourceConfig", {"Expression": "SELECT *"}),
            _operation("cloudformation", "DescribeStacks"),
            _operation("cloudformation", "ListStackSets", {"Status": "ACTIVE"}),
        ),
    ),
    AwsCollectorV2(
        "regional-network",
        AwsScopeV2.REGIONAL,
        (
            _operation("ec2", "DescribeVpcs"),
            _operation("ec2", "DescribeSubnets"),
            _operation("ec2", "DescribeRouteTables"),
            _operation("ec2", "DescribeSecurityGroups"),
            _operation("ec2", "DescribeNetworkAcls"),
            _operation("ec2", "DescribeInternetGateways"),
            _operation("ec2", "DescribeNatGateways"),
            _operation("ec2", "DescribeVpcEndpoints"),
            _operation("ec2", "DescribeTransitGateways"),
            _operation("ec2", "DescribeNetworkInterfaces"),
            _operation("ec2", "DescribeAddresses"),
            _operation("elbv2", "DescribeLoadBalancers"),
            _operation("elbv2", "DescribeTargetGroups"),
        ),
    ),
    AwsCollectorV2(
        "regional-compute",
        AwsScopeV2.REGIONAL,
        (
            _operation("ec2", "DescribeInstances"),
            _operation("ec2", "DescribeImages", {"Owners": ["self"]}),
            _operation("autoscaling", "DescribeAutoScalingGroups"),
            _operation("lambda", "ListFunctions"),
            _operation("ecs", "ListClusters"),
            _operation("eks", "ListClusters"),
            _operation("batch", "DescribeComputeEnvironments"),
            _operation("apprunner", "ListServices"),
            _operation("lightsail", "GetInstances"),
        ),
    ),
    AwsCollectorV2(
        "regional-storage",
        AwsScopeV2.REGIONAL,
        (
            _operation("ec2", "DescribeVolumes"),
            _operation("ec2", "DescribeSnapshots", {"OwnerIds": ["self"]}),
            _operation("efs", "DescribeFileSystems"),
            _operation("fsx", "DescribeFileSystems"),
            _operation("storagegateway", "ListGateways"),
            _operation("backup", "ListBackupPlans"),
            _operation("backup", "ListBackupVaults"),
        ),
    ),
    AwsCollectorV2(
        "regional-databases",
        AwsScopeV2.REGIONAL,
        (
            _operation("rds", "DescribeDBInstances"),
            _operation("rds", "DescribeDBClusters"),
            _operation("dynamodb", "ListTables"),
            _operation("redshift", "DescribeClusters"),
            _operation("elasticache", "DescribeCacheClusters"),
            _operation("elasticache", "DescribeReplicationGroups"),
            _operation("memorydb", "DescribeClusters"),
            _operation("neptune", "DescribeDBClusters"),
            _operation("docdb", "DescribeDBClusters"),
            _operation("opensearch", "ListDomainNames"),
        ),
    ),
    AwsCollectorV2(
        "regional-applications",
        AwsScopeV2.REGIONAL,
        (
            _operation("apigateway", "GetRestApis"),
            _operation("apigatewayv2", "GetApis"),
            _operation("events", "ListRules"),
            _operation("stepfunctions", "ListStateMachines"),
            _operation("sqs", "ListQueues"),
            _operation("sns", "ListTopics"),
            _operation("sns", "ListSubscriptions"),
            _operation("kinesis", "ListStreams"),
            _operation("firehose", "ListDeliveryStreams"),
            _operation("mq", "ListBrokers"),
            _operation("codepipeline", "ListPipelines"),
            _operation("codebuild", "ListProjects"),
            _operation("codecommit", "ListRepositories"),
            _operation("amplify", "ListApps"),
        ),
    ),
    AwsCollectorV2(
        "regional-security",
        AwsScopeV2.REGIONAL,
        (
            _operation("accessanalyzer", "ListAnalyzers"),
            _operation("securityhub", "DescribeHub"),
            _operation("securityhub", "GetFindings"),
            _operation("guardduty", "ListDetectors"),
            _operation("inspector2", "ListFindings"),
            _operation("macie2", "ListFindings"),
            _operation("secretsmanager", "ListSecrets", {"IncludePlannedDeletion": True}),
            _operation("ssm", "DescribeParameters"),
            _operation("kms", "ListKeys"),
            _operation("kms", "ListAliases"),
            _operation("wafv2", "ListWebACLs", {"Scope": "REGIONAL"}),
        ),
    ),
    AwsCollectorV2(
        "regional-observability",
        AwsScopeV2.REGIONAL,
        (
            _operation("cloudwatch", "DescribeAlarms"),
            _operation("cloudwatch", "ListMetrics"),
            _operation("logs", "DescribeLogGroups"),
            _operation("cloudtrail", "DescribeTrails", {"IncludeShadowTrails": True}),
            _operation("cloudtrail", "LookupEvents"),
            _operation("config", "DescribeConfigurationRecorders"),
            _operation("config", "DescribeDeliveryChannels"),
            _operation("config", "DescribeConfigRules"),
            _operation("config", "DescribeConformancePacks"),
            _operation("xray", "GetGroups"),
        ),
    ),
    AwsCollectorV2(
        "regional-data-ai",
        AwsScopeV2.REGIONAL,
        (
            _operation("glue", "GetDatabases"),
            _operation("glue", "GetJobs"),
            _operation("glue", "GetCrawlers"),
            _operation("athena", "ListWorkGroups"),
            _operation("athena", "ListDataCatalogs"),
            _operation("emr", "ListClusters"),
            _operation("sagemaker", "ListEndpoints"),
            _operation("sagemaker", "ListModels"),
            _operation("sagemaker", "ListNotebookInstances"),
            _operation("bedrock", "ListCustomModels"),
            _operation("bedrock", "ListProvisionedModelThroughputs"),
            _operation("mwaa", "ListEnvironments"),
        ),
    ),
)


def aws_collector_v2(collector_id: str) -> AwsCollectorV2:
    matches = [collector for collector in AWS_COLLECTORS if collector.collector_id == collector_id]
    if len(matches) != 1:
        raise ValueError("AWS collector is outside the fixed manifest")
    return matches[0]


def aws_coverage_key_v2(
    *,
    profile_name: str,
    account_id: str,
    collector_id: str,
    region_name: str,
    service_name: str,
    operation_name: str,
) -> str:
    return (
        f"{profile_name}/{account_id}/{collector_id}/{region_name}/{service_name}/{operation_name}"
    )
