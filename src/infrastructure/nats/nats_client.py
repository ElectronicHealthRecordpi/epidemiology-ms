"""
NATS client wrapper that speaks the NestJS microservice transport format.

NestJS NATS message format:
  - Request subject  : JSON.stringify(pattern), e.g. '{"cmd":"find-all-patients"}'
  - Request body     : { "id": "<uuid>", "data": <payload> }
  - Response body    : { "id": "<uuid>", "response": <result> }
                    or { "id": "<uuid>", "err": { ... } }
"""
import json
import uuid
import logging
from typing import Any

import nats
from nats.aio.client import Client as NATSClient

logger = logging.getLogger(__name__)


class NatsRequestClient:
    """Sends request-response messages compatible with the NestJS NATS transport."""

    def __init__(self, nc: NATSClient) -> None:
        self._nc = nc

    async def send(self, pattern: dict, data: Any, timeout: float = 15.0) -> Any:
        subject = json.dumps(pattern, separators=(",", ":"))
        correlation_id = str(uuid.uuid4())
        payload = json.dumps({"id": correlation_id, "data": data}).encode()

        try:
            msg = await self._nc.request(subject, payload, timeout=timeout)
        except nats.errors.TimeoutError as exc:
            raise TimeoutError(
                f"NATS request to '{subject}' timed out after {timeout}s"
            ) from exc

        body = json.loads(msg.data.decode())

        err = body.get("err")
        if err:
            raise RuntimeError(f"RPC error from '{subject}': {err}")

        return body.get("response")
