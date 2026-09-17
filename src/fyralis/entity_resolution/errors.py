from fyralis.foundation import FyralisError


class EntityResolutionError(FyralisError):
    pass


class ExtractionCommandConflict(EntityResolutionError):
    pass


class CandidateSetCommandConflict(EntityResolutionError):
    pass


class ShadowScoreCommandConflict(EntityResolutionError):
    pass


class ContextualCommitRejected(EntityResolutionError):
    pass


class ProvisionalCommandConflict(EntityResolutionError):
    pass


class ProvisionalFormationRejected(EntityResolutionError):
    pass


class ProvisionalTransitionConflict(EntityResolutionError):
    pass


class ProvisionalPromotionRejected(EntityResolutionError):
    pass


class ProvisionalResolutionConflict(EntityResolutionError):
    pass


class IdentityLifecycleConflict(EntityResolutionError):
    pass


class EntityResolutionRuntimeConflict(EntityResolutionError):
    pass


class AmbiguityCommandConflict(EntityResolutionError):
    pass


class IdentityLifecycleCommandConflict(EntityResolutionError):
    pass


class ReviewCommandConflict(EntityResolutionError):
    pass


class ReviewCaseConflict(EntityResolutionError):
    pass


class ReviewSelectionConflict(EntityResolutionError):
    pass


class EvidenceNotAccessible(EntityResolutionError):
    pass


class EvidenceMentionMismatch(EntityResolutionError):
    pass


class SourceIdentityProfileMismatch(EntityResolutionError):
    pass


class SourceIdentityProfileNotFound(EntityResolutionError):
    pass
