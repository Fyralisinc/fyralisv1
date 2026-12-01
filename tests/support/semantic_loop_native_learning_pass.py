"""Shared scenario builders; contains no test cases."""

from tests.support.semantic_loop_scientific_learning import ScientificModel


class PassModel(ScientificModel):
    def __init__(self, *, stop=None, empty=False):
        super().__init__(contextualize_non_support=True, neutralize_first_non_support=True)
        self.seed_count = 2
        self.sessions = 0
        self.stop = stop
        self.empty = empty
        self.prepared = []

    def run_learning_pass_with_tools(self, request, select, prepare, *, resume_seed_ids=None):
        from fyralis.semantic_loop.scientific_learning import LearningDiscoveryOutput

        self.sessions += 1
        if resume_seed_ids is None:
            output = LearningDiscoveryOutput() if self.empty else self.discover_learning(request)
            ids = select(output)
        else:
            ids = resume_seed_ids
        for index, seed_id in enumerate(ids):
            question = prepare(seed_id)
            self.prepared.append(question)
            if index == 1 and self.stop == "before_second":
                raise RuntimeError("interrupted second question")
            self.write = index == 0
            output = self.test_learning_hypothesis(question.current())
            assert question.explain is not None
            question.explain(output.reason)
            question.submit(output)
        if self.stop == "tail":
            raise RuntimeError("lost provider tail")
        if self.stop == "ack_tail":
            from fyralis.providers.codex_transport import CodexCliProtocolError

            raise CodexCliProtocolError(
                "Adapter lost its final in-memory acknowledgement",
                failure_category="protocol_learning_pass_unacknowledged",
            )
