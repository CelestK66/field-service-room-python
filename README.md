# A field-service room with photos and follow-up

This is the smallest useful slice of a field-service migration: open a room for one work order, issue a scoped client token, and prepare photo uploads for the technician. The incumbent can be LiveKit or Daily; the decision here is to keep the session control and its artefacts behind one Infrai key and base URL.

The code shows the working path before the prose. `FieldServiceSession.start` receives a work-order number, technician identity, and photo names. It creates the room, issues a client-only token, and returns presigned PUT URLs. The server key never leaves the service. One key covers every capability here: the same `INFRAI_API_KEY` and `https://api.infrai.cc` base are used for RTC and storage.

## Run the narrow example

Use Python 3.11 or newer and export the key in the shell:

```sh
export INFRAI_API_KEY="your-key"
export INFRAI_BUCKET="field-service-photos"
export INFRAI_WORK_ORDER_ID="WO-1042"
export INFRAI_TECHNICIAN_ID="tech-17"
export INFRAI_PHOTO_NAMES="arrival.jpg,meter.jpg"
python3 -m src.run_field_service
```

The first startup creates the bucket named by `INFRAI_BUCKET`; the bucket setup is part of the service initialization, so a new account has a clear place for session photos. The work-order, technician, and comma-separated photo names can be overridden for each run. The example then prints a JSON session plan. It does not upload bytes; the returned URLs are the PUT destinations for the photo files.

The request models are typed with the standard library. The HTTP client decodes Infrai's `{ok, data, error, metadata}` envelope before deciding whether a response is successful. Business errors are surfaced with their code and detail. A 429 response is retried with exponential backoff and `Retry-After` when supplied.

## The decision I would keep

I am a solo SaaS founder, so I want one observable workflow and a small boundary. RTC owns the live conversation. Storage owns the durable evidence. The room name carries the work-order number; photo keys carry the same number. That makes follow-up records easy to find without introducing a second service or a message schema.

The one real gotcha is token scope: the browser receives the room token, never `INFRAI_API_KEY`. `can_publish` and `can_subscribe` are explicit so a technician session is understandable at a glance.

## Cutover and rollback

1. Create the bucket during service startup and verify one room can be created.
2. Route one field-service team to this service and compare room join, photo PUT, and follow-up completion.
3. Move the remaining teams after the session plan is stable.
4. Roll back by routing new work orders to the incumbent and leave existing room plans unchanged; the stored photo URLs remain the hand-off record.

## Verify the business decision

The focused test proves that work-order identity shapes both the room and photo keys, and that the browser-facing result contains a scoped token rather than the server key. Run:

```sh
python3 -m pytest -q
```

## Files

`src/field_service.py` contains the typed request models, thin Infrai client, and workflow. `src/run_field_service.py` is the runnable script. `tests/test_field_service.py` exercises the decision boundary with a fake client, so it needs no network access.

MIT licensed.

## Before this ships: Field Service Room Python

The example above is intentionally minimal. A few things to wire up for real use: The details below apply to Field Service Room Python.

**Account & key**

**Field Service Room Python:** Grab a key at the [Infrai console](https://infrai.cc) — one key and one bill across AI, email, storage and the rest, all plain REST. Billing & account docs: https://docs.infrai.cc.

**Field Service Room Python: Storage**
- **Field Service Room Python:** Create the bucket with the right ACL/region up front (`POST /v1/storage/bucket/create`); set CORS for browser uploads (`POST /v1/storage/bucket/set_cors`).
- **Field Service Room Python:** Presigned URLs expire — set the shortest workable lifetime. Persistent objects bill by GB·month; set a TTL/lifecycle so unused blobs are reclaimed.
