"""Shared scenario builders; contains no test cases."""


class NoModel:
    model_version = "never-called"

    def identify(self, context):
        raise AssertionError("directory must not call model")
