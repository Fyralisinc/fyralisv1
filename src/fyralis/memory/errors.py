from fyralis.foundation import FyralisError


class MemoryConflict(FyralisError):
    pass


class MemoryRunConflict(MemoryConflict):
    pass


class MemoryTargetConflict(MemoryConflict):
    pass


class MemoryDuplicateConflict(MemoryConflict):
    pass


class MemoryAccessDenied(MemoryConflict):
    pass


class MemoryBindingDrift(MemoryConflict):
    pass


class MemoryObjectDrift(MemoryConflict):
    pass


class MemoryOutboxClaimConflict(MemoryConflict):
    pass
