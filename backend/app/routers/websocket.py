import asyncio

from fastapi import APIRouter, WebSocket, WebSocketDisconnect, status
from app.services.websocket_manager import ws_manager
from app.security.jwt import decode_token
from app.models.user import UserRole

router = APIRouter(prefix="/ws", tags=["WebSocket Notifications"])

@router.websocket("/notifications")
async def websocket_notifications_endpoint(websocket: WebSocket):
    """
    WebSocket endpoint for real-time notification push & live attendance events.
    """
    connected = False
    try:
        await websocket.accept()
        auth_message = await asyncio.wait_for(websocket.receive_text(), timeout=10)
        if not auth_message.startswith("Bearer "):
            await websocket.close(code=status.WS_1008_POLICY_VIOLATION)
            return

        payload = decode_token(auth_message.removeprefix("Bearer "))
        if payload is None or payload.get("type") != "access":
            await websocket.close(code=status.WS_1008_POLICY_VIOLATION)
            return

        role = payload.get("role")
        if role == UserRole.ADMIN.value:
            effective_channel = "admin"
        elif role == UserRole.TEACHER.value:
            effective_channel = "teacher"
        else:
            await websocket.close(code=status.WS_1008_POLICY_VIOLATION)
            return

        ws_manager.register(websocket, channel=effective_channel)
        connected = True
        # Send initial confirmation connection payload
        await websocket.send_json({
            "event": "connected",
            "message": "Connected to EduTrack AI real-time notification stream.",
            "channel": effective_channel
        })
        
        while True:
            # Keep connection open and receive ping/messages from client
            data = await websocket.receive_text()
            # Echo back pong or handle client commands if needed
            if data == "ping":
                await websocket.send_json({"event": "pong"})

    except asyncio.TimeoutError:
        await websocket.close(code=status.WS_1008_POLICY_VIOLATION)
    except WebSocketDisconnect:
        if connected:
            ws_manager.disconnect(websocket)
    except Exception:
        if connected:
            ws_manager.disconnect(websocket)
