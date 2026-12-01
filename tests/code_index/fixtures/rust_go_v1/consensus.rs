pub struct BlockVerifier {
    limit: usize,
}

impl BlockVerifier {
    pub fn verify(&self, block: &str) -> bool {
        !block.is_empty()
    }
}

pub trait Checkpoint {
    fn height(&self) -> u64;
}

pub fn résumé_height() -> u64 { 42 }
