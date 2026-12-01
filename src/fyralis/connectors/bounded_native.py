from pydantic import ValidationError

from fyralis.connectors.ashby import AshbyJobControlV1
from fyralis.connectors.aws import AwsControlV1
from fyralis.connectors.figma import FigmaControlV1
from fyralis.connectors.hibob import HiBobControlV1
from fyralis.connectors.miro import MiroControlV1


def validate_bounded_native_control_v1(source: str, schema: str, payload: bytes) -> None:
    """Validate one exact source control without exposing source models to application code."""

    try:
        if source == "ashby" and schema == "ashby-job-control-v1":
            AshbyJobControlV1.model_validate_json(payload, strict=True)
        elif source == "aws" and schema == "aws-native-control-v1":
            AwsControlV1.model_validate_json(payload, strict=True)
        elif source == "figma" and schema == "figma-native-control-v1":
            FigmaControlV1.model_validate_json(payload, strict=True)
        elif source == "hibob" and schema == "hibob-native-control-v1":
            HiBobControlV1.model_validate_json(payload, strict=True)
        elif source == "miro" and schema == "miro-native-control-v1":
            MiroControlV1.model_validate_json(payload, strict=True)
        else:
            raise ValueError("unsupported bounded-source control record")
    except (ValidationError, ValueError) as error:
        raise ValueError("invalid bounded-source control record") from error


__all__ = ["validate_bounded_native_control_v1"]
