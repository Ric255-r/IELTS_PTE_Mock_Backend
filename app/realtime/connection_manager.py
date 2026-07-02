from fastapi import WebSocket

"""
 * Penyimpanan koneksi websocket aktif.
 *
 * Untuk kebutuhan sederhana, list global ini cukup.
 * Jika aplikasi bertambah kompleks, ganti dengan manager class.
 """

websocket_connections: list[WebSocket] = []
