from fyralis.foundation import FyralisError


class EvidenceError(FyralisError):
    """Base for Evidence Ledger failures."""


class SourceDescriptorNotFound(EvidenceError):
    pass


class SourceDescriptorConflict(EvidenceError):
    pass


class EvidencePayloadConflict(EvidenceError):
    pass


class EvidenceCommandConflict(EvidenceError):
    pass


class OutboxClaimConflict(EvidenceError):
    pass


class DocumentCommandConflict(EvidenceError):
    pass


class DocumentRevisionConflict(EvidenceError):
    pass


class DocumentHeadConflict(EvidenceError):
    pass


class DocumentOutboxClaimConflict(EvidenceError):
    pass
