from __future__ import annotations

import asyncio
import os
import socket

from dotenv import load_dotenv

SRC_DIR = os.path.dirname(os.path.abspath(__file__))
PROJECT_ROOT = os.path.dirname(SRC_DIR)
load_dotenv(os.path.join(PROJECT_ROOT, ".env"))

import uvicorn

from api.app import create_app
from bot import TOKEN, bot


def listen_socket(port: int) -> socket.socket:
    """IPv4·IPv6를 함께 받는 소켓. Railway 내부망은 IPv6, 외부·로컬 접속은 IPv4로 들어올 수 있다.
    (uvicorn에 host='::'만 주면 asyncio가 IPv6 전용으로 열어 IPv4 접속을 못 받는다)"""
    try:
        sock = socket.socket(socket.AF_INET6, socket.SOCK_STREAM)
        try:
            sock.setsockopt(socket.IPPROTO_IPV6, socket.IPV6_V6ONLY, 0)
            sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
            sock.bind(("::", port))
            return sock
        except (OSError, AttributeError):
            sock.close()
    except OSError:
        pass
    sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
    sock.bind(("0.0.0.0", port))
    return sock


async def main() -> None:
    app = create_app(bot)
    port = int(os.getenv("PORT", "8000"))
    sock = listen_socket(port)
    config = uvicorn.Config(
        app,
        log_level="info",
    )
    server = uvicorn.Server(config)
    server.install_signal_handlers = False

    print(f"REST API 시작 : 포트 {port} (IPv4·IPv6)")
    try:
        await asyncio.gather(
            bot.start(TOKEN),
            server.serve(sockets=[sock]),
        )
    finally:
        if not bot.is_closed():
            await bot.close()


if __name__ == "__main__":
    asyncio.run(main())
