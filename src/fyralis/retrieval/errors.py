from fyralis.foundation import FyralisError


class RetrievalError(FyralisError):
    pass


class RetrievalNotFound(RetrievalError):
    pass


class RetrievalHandleError(RetrievalError):
    pass


class RetrievalStaleSnapshot(RetrievalError):
    pass


class RetrievalBudgetExceeded(RetrievalError):
    pass
