package worker

import "example.com/fyralis/scipgo/checkpoint"

func Resume(store checkpoint.Store, key string) string {
	return store.Load(key)
}
