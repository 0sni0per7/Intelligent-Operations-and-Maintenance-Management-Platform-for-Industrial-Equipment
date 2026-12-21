import uuid


class DeviceLifecycleError(Exception):
    """Base class for device lifecycle business failures."""


class DeviceNotFound(DeviceLifecycleError):
    def __init__(self, device_id: uuid.UUID) -> None:
        self.device_id = device_id
        super().__init__(f"Device not found: {device_id}")


class ActiveDeletionCycleExists(DeviceLifecycleError):
    def __init__(self, device_id: uuid.UUID) -> None:
        self.device_id = device_id
        super().__init__(f"Device already has an active deletion cycle: {device_id}")


class DeletionCycleNotFound(DeviceLifecycleError):
    def __init__(self, device_id: uuid.UUID) -> None:
        self.device_id = device_id
        super().__init__(f"Device has no active deletion cycle: {device_id}")


class DeviceVersionConflict(DeviceLifecycleError):
    def __init__(self, expected: int, actual: int) -> None:
        self.expected = expected
        self.actual = actual
        super().__init__("Device version conflict")


class IdempotencyConflict(DeviceLifecycleError):
    def __init__(self, idempotency_key: str) -> None:
        self.idempotency_key = idempotency_key
        super().__init__(
            f"Idempotency key was already used with a different request: "
            f"{idempotency_key}"
        )


class InvalidStatusTransition(DeviceLifecycleError):
    def __init__(
        self,
        current: str,
        target: str,
        message: str | None = None,
    ) -> None:
        self.current = current
        self.target = target
        super().__init__(
            message
            or f"Invalid device status transition: {current} -> {target}"
        )


class InvalidStatusReason(DeviceLifecycleError):
    def __init__(self, message: str = "A status transition reason is required") -> None:
        super().__init__(message)


class DeviceInRecycleBin(DeviceLifecycleError):
    def __init__(self, device_id: uuid.UUID | None = None) -> None:
        self.device_id = device_id
        suffix = f": {device_id}" if device_id is not None else ""
        super().__init__(f"Device is in the recycle bin{suffix}")


class DeviceNotInRecycleBin(DeviceLifecycleError):
    def __init__(self, device_id: uuid.UUID) -> None:
        self.device_id = device_id
        super().__init__(f"Device is not in the recycle bin: {device_id}")


class InvalidDeletionReason(DeviceLifecycleError):
    def __init__(self, reason_code: str, message: str) -> None:
        self.reason_code = reason_code
        super().__init__(message)


class InvalidRetentionExpiry(DeviceLifecycleError):
    def __init__(self, message: str) -> None:
        super().__init__(message)


class DeletionReasonCorrectionInvalid(DeviceLifecycleError):
    def __init__(self, message: str) -> None:
        super().__init__(message)

