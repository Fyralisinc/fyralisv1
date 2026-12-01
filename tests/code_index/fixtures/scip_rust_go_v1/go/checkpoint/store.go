package checkpoint

type Store interface {
	Load(key string) string
}
