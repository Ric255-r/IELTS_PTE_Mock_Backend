from fastapi import APIRouter, WebSocket, WebSocketDisconnect

from app.realtime.connection_manager import websocket_connections

"""
 * Router websocket realtime.
 *
 * Endpoint ini memakai connection manager sederhana berbasis list
 * untuk menyimpan koneksi websocket aktif.
 """

router = APIRouter(prefix="/realtime", tags=["Realtime"])


@router.websocket("/ws")
async def websocket_endpoint(websocket: WebSocket):
  """
   * Endpoint websocket echo sederhana untuk starter project.
   *
   * @param WebSocket websocket Koneksi websocket client.
   * @return None
   """
  await websocket.accept()
  websocket_connections.append(websocket)
  try:
    while True:
      message = await websocket.receive_text()
      await websocket.send_text(f"echo: {message}")
  except WebSocketDisconnect:
    if websocket in websocket_connections:
      websocket_connections.remove(websocket)
