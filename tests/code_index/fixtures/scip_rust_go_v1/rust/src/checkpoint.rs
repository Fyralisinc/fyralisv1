pub trait CheckpointStore {
    fn load(&self, key: u64) -> u64;
}

pub struct MemoryStore;

impl CheckpointStore for MemoryStore {
    fn load(&self, key: u64) -> u64 {
        key
    }
}
