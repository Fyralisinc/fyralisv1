package checkpoint

type Memory struct{}

func (Memory) Load(key string) string {
	return "resume:" + key
}
