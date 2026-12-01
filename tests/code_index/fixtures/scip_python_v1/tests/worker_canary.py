from atlas.checkpoint import CheckpointStore
from atlas.worker import resume_job


def verify_resume_job() -> None:
    result = "🚀" + resume_job(CheckpointStore(), "Retry-A")
    assert result == "🚀Retry-A"
