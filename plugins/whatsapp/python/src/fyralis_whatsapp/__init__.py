"""WhatsApp channel plugin; importing it never pairs or contacts a provider."""

from fyralis import __version__

__all__ = ["__version__"]

from fyralis.gateway.compatibility import verify_plugin_candidate

verify_plugin_candidate(__file__)
