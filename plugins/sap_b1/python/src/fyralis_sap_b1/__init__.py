"""SAP B1 gateway binding; optional vendor clients remain lazy native dependencies."""

from .adapter import SapB1SourceAdapter
from .registration import source_profile

__all__ = ["SapB1SourceAdapter", "source_profile"]

from fyralis.gateway.compatibility import verify_plugin_candidate

verify_plugin_candidate(__file__)
