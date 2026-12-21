import uuid


class DeviceCRUDError(Exception):
    """Base class for Device CRUD business failures."""


class DeviceCodeConflict(DeviceCRUDError):
    def __init__(self, device_code: str) -> None:
        self.device_code = device_code
        super().__init__(f"Device code already exists: {device_code}")


class ResponsibleUserUnavailable(DeviceCRUDError):
    def __init__(self, user_id: uuid.UUID) -> None:
        self.user_id = user_id
        super().__init__(f"Responsible user is missing or inactive: {user_id}")


class DeviceCategoriesNotFound(DeviceCRUDError):
    def __init__(self, missing_ids: set[uuid.UUID]) -> None:
        self.missing_ids = missing_ids
        missing = ", ".join(str(item) for item in sorted(missing_ids, key=str))
        super().__init__(f"Device categories not found: {missing}")


class DeviceCategoryInUse(DeviceCRUDError):
    def __init__(self, category_id: uuid.UUID) -> None:
        self.category_id = category_id
        super().__init__(f"Device category is still referenced: {category_id}")


class DeviceCategoryNameConflict(DeviceCRUDError):
    def __init__(self, name: str) -> None:
        self.name = name
        super().__init__(f"Device category name already exists: {name}")
