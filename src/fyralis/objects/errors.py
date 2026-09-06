from fyralis.foundation import FyralisError


class ObjectRegistryError(FyralisError):
    pass


class ObjectNotFound(ObjectRegistryError):
    pass


class ObjectAccessDenied(ObjectRegistryError):
    pass


class ObjectCommandConflict(ObjectRegistryError):
    pass


class ObjectSourceIdentityConflict(ObjectRegistryError):
    pass


class ObjectIdentityLifecycleConflict(ObjectRegistryError):
    pass


class EvidenceNotAccessible(ObjectRegistryError):
    pass


class EvidenceMentionMismatch(ObjectRegistryError):
    pass


class BindingConflict(ObjectRegistryError):
    pass


class ObjectMergeConflict(ObjectRegistryError):
    pass


class ObjectOutboxClaimConflict(ObjectRegistryError):
    pass
