from collections.abc import Iterator
from typing import Any, cast

from app.main import app

DEVICE_OPERATIONS = {
    "/api/v1/devices/": {"get", "post"},
    "/api/v1/devices/batch-deletions": {"post"},
    "/api/v1/devices/{device_id}": {"get", "put", "delete"},
    "/api/v1/devices/{device_id}/status-transitions": {"post"},
    "/api/v1/device-categories/": {"get", "post"},
    "/api/v1/device-categories/{category_id}": {"get", "put", "delete"},
    "/api/v1/device-recycle-bin/": {"get"},
    "/api/v1/device-recycle-bin/batch-restores": {"post"},
    "/api/v1/device-recycle-bin/{device_id}/restore": {"post"},
    "/api/v1/device-recycle-bin/{device_id}/retention": {"patch"},
    "/api/v1/device-recycle-bin/{device_id}/reason-corrections": {"post"},
}


def get_openapi_spec() -> dict[str, Any]:
    return app.openapi()


def get_operation(spec: dict[str, Any], path: str, method: str) -> dict[str, Any]:
    return cast(dict[str, Any], spec["paths"][path][method])


def get_response_schema(operation: dict[str, Any], status_code: str) -> dict[str, Any]:
    return cast(
        dict[str, Any],
        operation["responses"][status_code]["content"]["application/json"]["schema"],
    )


def schema_references(schema: dict[str, Any]) -> Iterator[str]:
    if "$ref" in schema:
        yield schema["$ref"]
    for value in schema.values():
        if isinstance(value, dict):
            yield from schema_references(value)
        elif isinstance(value, list):
            for item in value:
                if isinstance(item, dict):
                    yield from schema_references(item)


def is_nullable_schema(schema: dict[str, Any]) -> bool:
    if schema.get("type") == "null":
        return True
    return any(
        is_nullable_schema(candidate)
        for key in ("anyOf", "oneOf")
        for candidate in schema.get(key, [])
    )


def test_all_device_openapi_operations_exist() -> None:
    spec = get_openapi_spec()

    for path, expected_methods in DEVICE_OPERATIONS.items():
        assert path in spec["paths"]
        assert expected_methods.issubset(spec["paths"][path])


def test_device_operation_ids_are_unique() -> None:
    spec = get_openapi_spec()
    operation_ids = [
        get_operation(spec, path, method)["operationId"]
        for path, methods in DEVICE_OPERATIONS.items()
        for method in methods
    ]

    assert len(operation_ids) == 17
    assert len(operation_ids) == len(set(operation_ids))


def test_all_device_operations_require_bearer_security() -> None:
    spec = get_openapi_spec()

    for path, methods in DEVICE_OPERATIONS.items():
        for method in methods:
            operation = get_operation(spec, path, method)
            assert operation["security"] == [{"OAuth2PasswordBearer": []}]


def test_device_write_operations_declare_forbidden_response() -> None:
    spec = get_openapi_spec()
    write_operations = (
        ("/api/v1/devices/", "post"),
        ("/api/v1/devices/{device_id}", "put"),
        ("/api/v1/devices/{device_id}", "delete"),
        ("/api/v1/devices/batch-deletions", "post"),
        ("/api/v1/devices/{device_id}/status-transitions", "post"),
        ("/api/v1/device-categories/", "post"),
        ("/api/v1/device-categories/{category_id}", "put"),
        ("/api/v1/device-categories/{category_id}", "delete"),
        ("/api/v1/device-recycle-bin/batch-restores", "post"),
        ("/api/v1/device-recycle-bin/{device_id}/restore", "post"),
        ("/api/v1/device-recycle-bin/{device_id}/retention", "patch"),
        (
            "/api/v1/device-recycle-bin/{device_id}/reason-corrections",
            "post",
        ),
    )

    for path, method in write_operations:
        assert "403" in get_operation(spec, path, method)["responses"]


def test_device_operations_declare_expected_error_responses() -> None:
    spec = get_openapi_spec()

    for path, methods in DEVICE_OPERATIONS.items():
        for method in methods:
            operation = get_operation(spec, path, method)
            assert "401" in operation["responses"]

    not_found_operations = (
        ("/api/v1/devices/{device_id}", "get"),
        ("/api/v1/devices/{device_id}", "put"),
        ("/api/v1/devices/{device_id}", "delete"),
        ("/api/v1/device-categories/{category_id}", "get"),
        ("/api/v1/device-categories/{category_id}", "put"),
        ("/api/v1/device-categories/{category_id}", "delete"),
    )
    for path, method in not_found_operations:
        assert "404" in get_operation(spec, path, method)["responses"]

    conflict_operations = (
        ("/api/v1/devices/", "post"),
        ("/api/v1/devices/{device_id}", "put"),
        ("/api/v1/device-categories/", "post"),
        ("/api/v1/device-categories/{category_id}", "put"),
        ("/api/v1/device-categories/{category_id}", "delete"),
    )
    for path, method in conflict_operations:
        assert "409" in get_operation(spec, path, method)["responses"]


def test_business_and_validation_422_are_both_documented() -> None:
    spec = get_openapi_spec()

    for path, method in (
        ("/api/v1/devices/", "post"),
        ("/api/v1/devices/{device_id}", "put"),
    ):
        schema = get_response_schema(
            get_operation(spec, path, method),
            "422",
        )
        references = set(schema_references(schema))
        assert "#/components/schemas/ValidationErrorDetail" in references
        assert "#/components/schemas/ErrorDetail" in references


def test_update_schema_nullability_contract() -> None:
    schemas = get_openapi_spec()["components"]["schemas"]
    device_properties = schemas["DeviceUpdate"]["properties"]
    category_properties = schemas["DeviceCategoryUpdate"]["properties"]

    for field_name in ("device_code", "name"):
        assert not is_nullable_schema(device_properties[field_name])
    assert is_nullable_schema(device_properties["responsible_user_id"])
    assert "status" not in device_properties
    assert "expected_version" in schemas["DeviceUpdate"]["required"]
    assert "status" not in schemas["DeviceCreate"]["properties"]
    assert not is_nullable_schema(category_properties["name"])
    assert is_nullable_schema(category_properties["description"])


def test_device_public_status_is_required() -> None:
    schema = get_openapi_spec()["components"]["schemas"]["DevicePublic"]

    assert "status" in schema["required"]
    assert "version" in schema["required"]
    assert schema["properties"]["status"] == {
        "$ref": "#/components/schemas/DeviceStatus"
    }


def test_device_code_query_has_max_length() -> None:
    spec = get_openapi_spec()
    operation = get_operation(spec, "/api/v1/devices/", "get")
    device_code_parameter = next(
        parameter
        for parameter in operation["parameters"]
        if parameter["name"] == "device_code"
    )

    assert device_code_parameter["schema"]["anyOf"][0]["maxLength"] == 64


def test_device_code_documents_case_sensitive_semantics() -> None:
    schemas = get_openapi_spec()["components"]["schemas"]
    description = schemas["DeviceCreate"]["properties"]["device_code"]["description"]

    assert "case-sensitive" in description


def test_category_ids_description_documents_update_semantics() -> None:
    category_ids = get_openapi_spec()["components"]["schemas"]["DeviceUpdate"][
        "properties"
    ]["category_ids"]

    description = category_ids["description"]
    assert "omit" in description.lower()
    assert "empty array" in description.lower()
    assert "replace" in description.lower()


def test_status_reason_is_optional_in_contract_for_idle_transitions() -> None:
    schema = get_openapi_spec()["components"]["schemas"][
        "DeviceStatusTransitionRequest"
    ]

    assert "reason" not in schema["required"]
