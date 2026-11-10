package ledger

type BlockVerifier struct {
	Limit int
}

func (v *BlockVerifier) Verify(block string) bool {
	return block != ""
}

func NewVerifier() *BlockVerifier {
	return &BlockVerifier{Limit: 42}
}
