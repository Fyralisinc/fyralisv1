from enum import StrEnum


class TelegramOwnerFailureCodeV1(StrEnum):
    INTERNAL = "INTERNAL"
    BUFFER_LIMIT = "BUFFER_LIMIT"
    TIMEOUT = "TIMEOUT"
    NATIVE_REJECTED = "NATIVE_REJECTED"
    CANARY_REJECTED = "CANARY_REJECTED"


class TelegramUpdateCategoryV1(StrEnum):
    OPTION = "OPTION"
    CONNECTION = "CONNECTION"
    NOTIFICATION = "NOTIFICATION"
    PRESENTATION = "PRESENTATION"
    AUTH = "AUTH"
    USER = "USER"
    CHAT = "CHAT"
    GROUP = "GROUP"
    READ = "READ"
    ACCESS = "ACCESS"
    MESSAGE = "MESSAGE"
    DELETE = "DELETE"
    OTHER = "OTHER"


class TelegramOwnerPhaseV1(StrEnum):
    CONFIGURATION = "configuration"
    NATIVE_BINDING = "native_binding"
    SESSION_BOOTSTRAP = "session_bootstrap"
    REQUEST = "request"
    AUTHORIZATION_STATE = "authorization_state"
    REQUEST_QR_AUTHORIZATION = "request_qr_authorization"
    SET_PHONE_NUMBER = "set_phone_number"
    CANCEL_PENDING_QR = "cancel_pending_qr"
    SUBMIT_AUTHENTICATION_CODE = "submit_authentication_code"
    SUBMIT_AUTHENTICATION_PASSWORD = "submit_authentication_password"
    ACCOUNT_IDENTITY = "account_identity"
    DIALOG_PAGE = "dialog_page"
    HISTORY_PAGE = "history_page"
    UPDATE_BATCH = "update_batch"
    CANARY_CONFIGURATION = "canary_configuration"
    CANARY_AUTHORIZATION = "canary_authorization"
    CANARY_ACCOUNT = "canary_account"
    CANARY_HISTORY = "canary_history"
    CANARY_PAGE = "canary_page"
    CANARY_NORMALIZATION = "canary_normalization"
    CANARY_STATE = "canary_state"


class TelegramAcquisitionError(Exception):
    """Safe Telegram onboarding/acquisition failure without secrets or source content."""


class TelegramMalformedResponse(TelegramAcquisitionError):
    """The provider-process response did not satisfy the selected closed contract."""


class TelegramNormalizationError(TelegramAcquisitionError):
    """Custodied Telegram bytes cannot be replayed into the closed semantic contract."""


class TelegramProcessRuntimeError(TelegramAcquisitionError, RuntimeError):
    """The provider-free owner process failed without exposing process or credential details."""

    def __init__(
        self,
        message: str,
        *,
        failure_code: TelegramOwnerFailureCodeV1 = TelegramOwnerFailureCodeV1.INTERNAL,
        native_error_code: int | None = None,
        buffer_counts: dict[TelegramUpdateCategoryV1, int] | None = None,
    ) -> None:
        super().__init__(message)
        self.failure_code = failure_code
        self.buffer_counts = buffer_counts
        self.native_error_code = (
            native_error_code
            if type(native_error_code) is int and 0 <= native_error_code <= 999
            else None
        )


class TelegramOwnerDiagnosticError(TelegramProcessRuntimeError):
    """Only closed enums and a validated numeric code cross the process boundary."""

    def __init__(
        self,
        *,
        phase: TelegramOwnerPhaseV1,
        failure_code: TelegramOwnerFailureCodeV1,
        native_error_code: int | None = None,
        buffer_counts: dict[TelegramUpdateCategoryV1, int] | None = None,
    ) -> None:
        super().__init__(
            f"Telegram runtime diagnostic: {phase.value}/{failure_code.value}",
            failure_code=failure_code,
            native_error_code=native_error_code,
            buffer_counts=buffer_counts,
        )
        self.phase = phase
