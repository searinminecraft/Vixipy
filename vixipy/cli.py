from __future__ import annotations

import asyncio
import argparse
from hypercorn import Config
from hypercorn.asyncio import serve
from typing import Optional

from . import app, __copyright__
from .bootstrap import bootstrap


class _Arguments:
    debug: bool
    binds: list[str]
    version: bool
    umask: Optional[int]
    user: Optional[int]
    group: Optional[int]
    no_browser: Optional[bool]


async def __bootstrapper():
    await bootstrap(app)


async def async_main(
    bind: list[str], user: Optional[str], group: Optional[str], umask: Optional[int]
):
    config = Config.from_mapping(
        include_server_header=False,
        bind=bind,
        user=user,
        group=group,
        umask=umask,
    )

    await bootstrap(app)
    await serve(app, config)


def main():
    parser = argparse.ArgumentParser(
        description="Yet another feature rich pixiv frontend"
    )
    parser.add_argument(
        "--debug", action="store_true", help="Run quart application in debug mode"
    )
    parser.add_argument(
        "-b",
        "--bind",
        dest="binds",
        help=""" The TCP host/address to bind to. Should be either host:port, host,
        unix:path or fd://num, e.g. 127.0.0.1:5000, 127.0.0.1,
        unix:/tmp/socket or fd://33 respectively.  """,
        default=[],
        action="append",
    )
    parser.add_argument(
        "-m",
        "--umask",
        dest="umask",
        default=None,
        help="Defines umask (permission) for unix sockets",
        type=int,
    )
    parser.add_argument(
        "-u",
        "--user",
        dest="user",
        default=None,
        help="User that will own the unix socket",
        type=int,
    )
    parser.add_argument(
        "-g",
        "--group",
        dest="group",
        default=None,
        help="Group that will own the unix socket",
        type=int,
    )
    parser.add_argument(
        "--no-browser",
        help="Do not spawn a web browser upon launch",
        action="store_true",
    )

    parser.add_argument("--version", action="store_true", help="Show version")

    args: _Arguments = parser.parse_args()

    if args.version:
        print("Vixipy version", app.config["VIXIPY_VERSION"])
        print(__copyright__)
        exit()

    if len(args.binds) == 0:
        args.binds = ["127.0.0.1:8000", "[::1]:8000"]

    app.config["BINDS"] = args.binds
    app.config["NO_BROWSER"] = args.no_browser

    if args.debug:
        app.before_serving(__bootstrapper)
        app.config["NO_BROWSER"] = True  # do not interfere when code is reloaded
        app.run(debug=True, host="[::]")
    else:
        asyncio.run(async_main(args.binds, args.user, args.group, args.umask))
