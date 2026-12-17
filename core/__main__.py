import argparse

import uvicorn

from .instance import BackendAlreadyRunning, backend_launcher


def main(argv: list[str] | None = None) -> None:
    """启动 SimpleVideoEdit 的 FastAPI 服务。"""
    parser = argparse.ArgumentParser(description="启动 SimpleVideoEdit 后端")
    parser.add_argument("--host", default="127.0.0.1", help="监听地址，默认 127.0.0.1。")
    parser.add_argument("--port", type=int, default=8000, help="监听端口，默认 8000。")
    parser.add_argument("--reload", action="store_true", help="代码修改后自动重启。")
    options = parser.parse_args(argv)
    try:
        with backend_launcher():
            uvicorn.run("core.api:app", host=options.host, port=options.port, reload=options.reload, workers=1,
                        timeout_graceful_shutdown=15)
    except BackendAlreadyRunning as error:
        parser.exit(1, f"{error}\n")


if __name__ == "__main__":
    main()
