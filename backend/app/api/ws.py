import logging
from typing import Optional

from fastapi import APIRouter, Query, WebSocket, WebSocketDisconnect, status

from backend.app.core.security import verify_ws_token

logger = logging.getLogger("pulsewa.ws_route")

router = APIRouter(tags=["websocket"])


@router.websocket("/ws")
@router.websocket("/ws/connection")
async def websocket_endpoint(
    websocket: WebSocket,
    token: Optional[str] = Query(default=None),
):
    if not verify_ws_token(token):
        await websocket.close(code=status.WS_1008_POLICY_VIOLATION)
        return

    ws_manager = websocket.app.state.ws_manager
    adapter = websocket.app.state.wa_adapter

    await ws_manager.connect(websocket)
    try:
        # Send immediate connection snapshot on connect
        current_status = adapter.get_status()
        await websocket.send_json(
            {"event": "connection", "data": current_status.model_dump(mode="json")}
        )
        while True:
            text = await websocket.receive_text()
            if text == "ping":
                await websocket.send_json({"event": "pong", "data": {}})
    except WebSocketDisconnect:
        await ws_manager.disconnect(websocket)
    except Exception as exc:
        logger.debug("WebSocket error: %s", exc)
        await ws_manager.disconnect(websocket)
