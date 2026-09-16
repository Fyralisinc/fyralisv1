use crate::checkpoint::CheckpointStore;

pub fn resume(store: &dyn CheckpointStore, key: u64) -> u64 {
    store.load(key)
}
