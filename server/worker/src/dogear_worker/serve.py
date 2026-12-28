"""The process of the assessment worker: ``python -m dogear_worker.serve --port 8001``."""

import argparse
from collections.abc import Sequence

import uvicorn

from dogear_logs.setup import CONFIGURATION

APP = "dogear_worker.app:create_app"


class Arguments(argparse.Namespace):
    host: str = "127.0.0.1"
    port: int = 8001
    reload: bool = False


def arguments(given: Sequence[str] | None = None) -> Arguments:
    parser = argparse.ArgumentParser(prog="dogear_worker.serve", description=__doc__)
    _ = parser.add_argument("--host", help="the address to listen on")
    _ = parser.add_argument("--port", type=int, help="the port to listen on")
    _ = parser.add_argument(
        "--reload", action="store_true", help="start again when the code changes"
    )
    return parser.parse_args(given, namespace=Arguments())


def main(given: Sequence[str] | None = None) -> None:
    """Run the HTTP server with the log lines of the app from its first line on."""
    chosen = arguments(given)
    uvicorn.run(
        APP,
        factory=True,
        host=chosen.host,
        port=chosen.port,
        reload=chosen.reload,
        log_config=CONFIGURATION,
        access_log=False,
    )


if __name__ == "__main__":
    main()
