"""Provider-free synthetic ERP qualification backbone."""

from typing import Any

from .synthetic import SyntheticCorpus, SyntheticErpService, read_page
from .types import ErpBoundsV1, ErpPageEnvelopeV1, ErpProviderFailure, ErpRawPageV1, decode_page

__all__ = [
    "ErpBoundsV1",
    "ErpCloudExecutorV1",
    "ErpPageEnvelopeV1",
    "ErpProviderFailure",
    "ErpRawPageV1",
    "SyntheticCorpus",
    "SyntheticErpService",
    "decode_page",
    "read_page",
]


def __getattr__(name: str) -> Any:
    if name == "ErpCloudExecutorV1":
        from .acquisition import ErpCloudExecutorV1

        return ErpCloudExecutorV1
    raise AttributeError(name)
