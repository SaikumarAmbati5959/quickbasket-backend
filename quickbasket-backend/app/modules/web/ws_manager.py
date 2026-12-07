
from typing import Dict, List

from fastapi import WebSocket
from fastapi.encoders import jsonable_encoder


class TrackingWSManager:

    def __init__(self):
        self.rooms: Dict[str, List[WebSocket]] = {}

    async def connect(
        self,
        order_id: str,
        websocket: WebSocket,
    ):
        await websocket.accept()
        self.rooms.setdefault(order_id, []).append(websocket)

        print(
            f"[Native WS] Connected to order room: {order_id}"
        )

    def disconnect(
        self,
        order_id: str,
        websocket: WebSocket,
    ):
        conns = self.rooms.get(order_id, [])

        if websocket in conns:
            conns.remove(websocket)

        if not conns:
            self.rooms.pop(order_id, None)

        print(
            f"[Native WS] Disconnected from order room: {order_id}"
        )

    async def broadcast(
        self,
        order_id: str,
        event: str,
        payload: dict,
    ):
        conns = self.rooms.get(order_id, [])

        message = {
            "event": event,
            **payload,
        }

        # Convert Decimal, datetime, UUID and other
        # non-JSON-native values before sending.
        encoded_message = jsonable_encoder(message)

        dead = []

        print(
            f"[Native WS] Broadcasting {event} "
            f"to {len(conns)} connection(s) "
            f"in order room {order_id}"
        )

        for ws in list(conns):
            try:
                await ws.send_json(encoded_message)

                print(
                    f"[Native WS] Successfully sent {event}"
                )

            except Exception as exc:
                print(
                    f"[Native WS] Send failed: {exc}"
                )
                dead.append(ws)

        for ws in dead:
            self.disconnect(order_id, ws)


ws_manager = TrackingWSManager()
