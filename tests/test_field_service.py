from typing import Any

from src.field_service import FieldServiceSession, WorkOrder


class FakeClient:
    def __init__(self) -> None:
        self.calls: list[tuple[str, str, dict[str, Any] | None]] = []

    def request(self, method: str, path: str, body: dict[str, Any] | None = None) -> dict[str, Any]:
        self.calls.append((method, path, body))
        if path == "/v1/rtc/room/create":
            return {"name": body["name"]}
        if path == "/v1/rtc/token/issue":
            return {"token": "scoped-room-token"}
        if path.startswith("/v1/storage/object/presign/"):
            return {"url": "https://upload.example/photo"}
        return {}


def test_work_order_identity_scopes_room_and_photo_plan() -> None:
    client = FakeClient()
    plan = FieldServiceSession(client, "field-service-photos").start(
        WorkOrder("WO-1042", "tech-17", ["arrival.jpg"])
    )

    assert plan.room["name"] == "work-order-WO-1042"
    assert plan.photo_uploads[0]["key"] == "work-orders/WO-1042/arrival.jpg"
    assert plan.token == "scoped-room-token"
    assert all(body is None or "key" not in body for _, _, body in client.calls)
