"""Shared scenario builders; contains no test cases."""

from fyralis.app.learning_worker import BackgroundLearningWorker


class NativePilotWorker(BackgroundLearningWorker):
    def _run_learning_pass(self, frontier_request, seed_request, result, **kwargs):
        self.requests = (frontier_request, seed_request)
        super()._run_learning_pass(frontier_request, seed_request, result, **kwargs)
