from __future__ import annotations

import json
import os
import random
import time
import urllib.error
import urllib.request
from dataclasses import asdict, dataclass
from typing import Any, Protocol


CANONICAL_IMPORT = "FieldServiceSession.start"


class InfraiError(RuntimeError):
    def __init__(self, code: str, detail: Any, status: int):
        super().__init__(f"{code}: {detail}")
        self.code = code
        self.detail = detail
        self.status = status


class SessionClient(Protocol):
    def request(self, method: str, path: str, body: dict[str, Any] | None = None) -> dict[str, Any]:
        pass


def _room_delete_path(room_name: str) -> str:
    return f"/v1/rtc/room/delete/{room_name}"


class InfraiClient:
    def __init__(self, key: str, base_url: str = "https://api.infrai.cc"):
        self.key = key
        self.base_url = base_url.rstrip("/")

    def request(self, method: str, path: str, body: dict[str, Any] | None = None) -> dict[str, Any]:
        payload = None if body is None else json.dumps(body).encode()
        request = urllib.request.Request(
            self.base_url + path,
            data=payload,
            headers={"Authorization": f"Bearer {self.key}", "Content-Type": "application/json"},
            method=method,
        )
        for attempt in range(4):
            try:
                with urllib.request.urlopen(request, timeout=20) as response:
                    status = response.status
                    raw = response.read()
                    retry_after = None
            except urllib.error.HTTPError as error:
                status = error.code
                raw = error.read()
                retry_after = error.headers.get("Retry-After")
            except urllib.error.URLError as error:
                raise RuntimeError(f"transport error: {error.reason}") from error
            envelope = json.loads(raw.decode() or "{}")
            if status == 429 and attempt < 3:
                delay = float(retry_after) if retry_after and retry_after.isdigit() else 2**attempt
                time.sleep(delay + random.random() / 10)
                continue
            if not envelope.get("ok"):
                error = envelope.get("error") or {}
                raise InfraiError(str(error.get("code", "REQUEST_REJECTED")), error, status)
            return envelope.get("data") or {}
        raise RuntimeError("request retry budget exhausted")


@dataclass(frozen=True)
class WorkOrder:
    work_order_id: str
    technician_id: str
    photo_names: list[str]


@dataclass(frozen=True)
class SessionPlan:
    room: dict[str, Any]
    token: str
    photo_uploads: list[dict[str, Any]]


class FieldServiceSession:
    def __init__(self, client: SessionClient, bucket: str):
        self.client = client
        self.bucket = bucket

    def start(self, work_order: WorkOrder) -> SessionPlan:
        self.client.request("POST", "/v1/storage/bucket/create", {"name": self.bucket})
        room = self.client.request("POST", "/v1/rtc/room/create", {
            "name": f"work-order-{work_order.work_order_id}",
            "max_participants": 4,
            "empty_timeout_s": 300,
            "region": "us-east",
        })
        room_name = str(room.get("name", f"work-order-{work_order.work_order_id}"))
        try:
            token_data = self.client.request("POST", "/v1/rtc/token/issue", {
                "room": room_name,
                "identity": work_order.technician_id,
                "display_name": work_order.technician_id,
                "ttl_s": 3600,
                "can_publish": True,
                "can_subscribe": True,
            })
            uploads = []
            for photo_name in work_order.photo_names:
                key = f"work-orders/{work_order.work_order_id}/{photo_name}"
                signed = self.client.request("POST", f"/v1/storage/object/presign/{self.bucket}/{key}", {
                    "op": "put",
                    "expires_seconds": 900,
                    "content_type": "image/jpeg",
                })
                uploads.append({"name": photo_name, "key": key, "url": signed.get("url", "")})
            return SessionPlan(room=room, token=str(token_data.get("token", "")), photo_uploads=uploads)
        except Exception:
            self.client.request("DELETE", _room_delete_path(room_name))
            raise


def start_from_environment() -> SessionPlan:
    key = os.environ["INFRAI_API_KEY"]
    bucket = os.environ.get("INFRAI_BUCKET", "field-service-photos")
    photo_names = [name for name in os.environ.get(
        "INFRAI_PHOTO_NAMES", "arrival.jpg,meter.jpg"
    ).split(",") if name]
    order = WorkOrder(
        os.environ.get("INFRAI_WORK_ORDER_ID", "WO-1042"),
        os.environ.get("INFRAI_TECHNICIAN_ID", "tech-17"),
        photo_names,
    )
    return FieldServiceSession(InfraiClient(key), bucket).start(order)


def plan_as_dict(plan: SessionPlan) -> dict[str, Any]:
    return asdict(plan)
