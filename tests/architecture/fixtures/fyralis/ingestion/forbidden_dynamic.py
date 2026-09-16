import importlib

DONOR_RUNTIME = importlib.import_module("fyraliscore.runtime")
DONOR_SERVICE = __import__("services.ingest")

__all__ = ["DONOR_RUNTIME", "DONOR_SERVICE"]
