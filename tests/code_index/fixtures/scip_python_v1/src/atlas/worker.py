from atlas.checkpoint import CheckpointStore


def resume_job(store: CheckpointStore, key: str) -> str:
    return store.load(key)
