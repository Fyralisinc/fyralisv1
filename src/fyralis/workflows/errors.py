from fyralis.foundation import FyralisError


class AssimilationError(FyralisError):
    pass


class AssimilationEventConflict(AssimilationError):
    pass


class AssimilationJobConflict(AssimilationError):
    pass


class ReconciliationError(FyralisError):
    pass


class ReconciliationEventConflict(ReconciliationError):
    pass


class ReconciliationScopeConflict(ReconciliationError):
    pass


class ReconciliationClaimConflict(ReconciliationError):
    pass
