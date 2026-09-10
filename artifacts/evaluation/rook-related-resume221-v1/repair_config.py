from fyralis.app.companyyear import CorpusExecutionConfig as BaseConfig
class RepairConfig(BaseConfig):
    max_semantic_repairs: int = 4
    def semantic_config(self, *, state_only=False):
        return super().semantic_config(state_only=state_only).model_copy(update={'max_semantic_repairs': self.max_semantic_repairs})
