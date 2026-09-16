"""Shared scenario builders; contains no test cases."""

from fyralis.app.learning_worker import BackgroundLearningWorker


class NativePilotWorker(BackgroundLearningWorker):
    def _run_learning_pass(self, frontier_request, seed_request, result):
        self.requests = (frontier_request, seed_request)
        outcome = self._loop.run_pass_with_tools(frontier_request, seed_request)
        result["learning_pass"] = outcome.model_dump(mode="json")
        result["seed_outcomes"] = [o.model_dump(mode="json") for o in outcome.outcomes]
