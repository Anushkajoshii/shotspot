"""Stop an oversized upload while it arrives, not after it has all been read.

FastAPI reads a whole form before the endpoint runs, so a size check inside
/recognise came too late: a 60 MB body was received in full and only then
refused. This sits in front: a declared length over the limit is refused at
once, and a body with no (or a false) length is cut off at the limit.
"""

from __future__ import annotations

from fastapi import HTTPException
from fastapi.responses import JSONResponse

ROOM_FOR_FORM = 65_536  # the multipart wrapper and the small fields around a photo
SMALL_BODY = 65_536  # every endpoint that takes JSON


class BodyLimit:
    def __init__(self, app, max_upload_bytes: int):
        self.app = app
        self.max_upload_bytes = max_upload_bytes

    async def __call__(self, scope, receive, send) -> None:
        if scope["type"] != "http":
            return await self.app(scope, receive, send)
        photo = scope["path"] == "/recognise"
        limit = self.max_upload_bytes + ROOM_FOR_FORM if photo else SMALL_BODY
        error = "image_too_large" if photo else "body_too_large"

        declared = dict(scope["headers"]).get(b"content-length", b"")
        if declared.isdigit() and int(declared) > limit:
            refusal = JSONResponse(
                status_code=413, content={"error": error}, headers={"Connection": "close"}
            )
            return await refusal(scope, receive, send)

        got = 0

        async def counted():
            nonlocal got
            message = await receive()
            if message["type"] == "http.request":
                got += len(message.get("body", b""))
                if got > limit:
                    raise HTTPException(status_code=413, detail=error)
            return message

        await self.app(scope, counted, send)
