from __future__ import annotations

import logging
import random
import asyncio
from asyncio import gather
from aiohttp import DummyCookieJar, ClientSession, TCPConnector
from aiohttp_socks import ProxyConnector
from quart import current_app
from typing import TYPE_CHECKING
from . import session as pixiv_session_handler
from .abc.users import UserSelfData
import os
import sys
import subprocess
import webbrowser

if TYPE_CHECKING:
    from quart import Quart

log = logging.getLogger("vixipy.bootstrap")


def init_logger(app: Quart):
    if app.config["DEBUG"]:
        loglevel = logging.DEBUG
        logging.getLogger("asyncio").setLevel(logging.ERROR)
    else:
        loglevel = logging.INFO

    if not app.config["DEBUG"]:
        logging.getLogger("vixipy.api").setLevel(
            logging.INFO if app.config["LOG_PIXIV"] else logging.WARNING
        )

    logging.basicConfig(
        level=loglevel,
        format=("%(asctime)s    %(name)s %(levelname)s: %(message)s"),
        style="%",
    )

    log.debug("Logger initialized.")


def init_msg(app: Quart):
    log.info("                ⠀⠀⠀⠀⢀⡴⣆⠀⠀⠀⠀⠀⣠⡀⠀⠀⠀⠀⠀⠀⣼⣿⡗⠀⠀⠀⠀")
    log.info("                ⠀⠀⠀⣠⠟⠀⠘⠷⠶⠶⠶⠾⠉⢳⡄⠀⠀⠀⠀⠀⣧⣿⠀⠀⠀⠀⠀")
    log.info("                ⠀⠀⣰⠃⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⢻⣤⣤⣤⣤⣤⣿⢿⣄⠀⠀⠀⠀")
    log.info(r" __   ____  __  ⠀⠀⡇⠀⢀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⣧⠀⠀⠀⠀⠀⠀⠙⣷⡴⠶⣦")
    log.info(r" \ \ / /\ \/ /  ⠀⠀⢱⡀⠀⠉⠉⠀⠀⠀⠀⠛⠃⠀⢠⡟⠂⠀⠀⢀⣀⣠⣤⠿⠞⠛⠋")
    log.info(r"  \ V /  >  <   ⣠⠾⠋⠙⣶⣤⣤⣤⣤⣤⣀⣠⣤⣾⣿⠴⠶⠚⠋⠉⠁⠀⠀⠀⠀⠀⠀")
    log.info(
        r"   \_/  /_/\_\  ⠛⠒⠛⠉⠉⠀⠀⠀⣴⠟⣣⡴⠛⠋⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀v%s",
        app.config["VIXIPY_VERSION"],
    )
    log.info("~~~~~~~~~~~~~~~~~~~~~~~~⠛⠛~~~~~~~~~~~~~~~~~~~~~~~~~")
    log.info("")
    log.info("Configuration:")
    log.info("  * Accept Language: %s", app.config["ACCEPT_LANGUAGE"])
    log.info("  * Acquire Session: %s", app.config["ACQUIRE_SESSION"])
    log.info("  * Instance Name: %s", app.config["INSTANCE_NAME"])
    log.info("  * Log HTTP Requests: %s", app.config["LOG_HTTP"])
    log.info("  * Log pixiv Requests: %s", app.config["LOG_PIXIV"])
    log.info("  * Cache pixiv Requests: %s", app.config["CACHE_PIXIV_REQUESTS"])
    if app.config["CACHE_PIXIV_REQUESTS"]:
        log.info("  * Cache TTL: %s", app.config["CACHE_TTL"])
    log.info("  * Using Account: %s", len(app.config["TOKEN"]) > 0)
    log.info("  * No R18: %s", app.config["NO_R18"] or app.config["NO_SENSITIVE"])
    log.info("  * No Sensitive Works: %s", app.config["NO_SENSITIVE"])
    log.info("  * Image Proxy: %s", app.config["IMG_PROXY"])
    log.info("  * Bypass Cloudflare: %s", app.config["PIXIV_DIRECT_CONNECTION"])
    log.info("  * Rate Limit Enabled: %s", app.config["QUART_RATE_LIMITER_ENABLED"])
    log.info("  * Debug: %s", app.config["DEBUG"])


async def init_clientsession(app: Quart):
    header_common = {
        "User-Agent": "Mozilla/5.0 (X11; Linux x86_64; rv:157.0) Gecko/20100101 Firefox/157.0",
        "Accept-Language": app.config["ACCEPT_LANGUAGE"],
        "Accept-Encoding": "gzip",
    }

    if proxy := app.config.get("PROXY"):
        log.info("Using proxy: %s", proxy)
        con = ProxyConnector.from_url(proxy)
    else:
        con = TCPConnector()

    app.pixiv: ClientSession = ClientSession(
        "https://www.pixiv.net",
        headers=header_common,
        connector_owner=False,
        cookie_jar=DummyCookieJar(),
        connector=con,
    )
    app.content_proxy: ClientSession = ClientSession(
        headers={**header_common, "Referer": "https://www.pixiv.net"},
        connector_owner=False,
        cookie_jar=DummyCookieJar(),
        connector=con,
    )
    app.pixivision: ClientSession = ClientSession(
        "https://www.pixivision.net",
        headers=header_common,
        connector_owner=False,
        cookie_jar=DummyCookieJar(),
        connector=con,
    )

    log.debug("HTTP client sessions initialized.")


class _InstanceAccount:
    def __init__(self, token, p_ab_d_id, p_ab_id, p_ab_id_2, yuid_b, csrf, data):
        self.token: str = token
        self.csrf: str = csrf
        self.yuid_b: str = yuid_b
        self.p_ab_d_id: int = int(p_ab_d_id)
        self.p_ab_id: int = int(p_ab_id)
        self.p_ab_id_2: int = int(p_ab_id_2)
        self.userdata: UserSelfData = data

    def __eq__(self, x):
        return x == self.token


async def _init_user(t: str):
    r = await current_app.pixiv.get(
        "/ajax/user/self", headers={"Cookie": "PHPSESSID=" + t}
    )

    if r.status != 200:
        log.error("Token %s is not working (banned account?), skipping...", t)
        r.close()
        return

    j = await r.json()
    data = UserSelfData(j)
    r.close()

    yuid_b, p_ab_d_id, p_ab_id, p_ab_id_2 = pixiv_session_handler._generate_ab_cookies()

    current_app.accounts.append(
        _InstanceAccount(
            token=t,
            p_ab_id=p_ab_id,
            p_ab_id_2=p_ab_id_2,
            p_ab_d_id=data.p_ab_d_id,
            yuid_b=yuid_b,
            csrf=data.csrf_token,
            data=data,
        )
    )

    log.info("Initialized user %s (%s)", data.id, data.name)


async def credential_init(app: Quart):
    if len(app.config["TOKEN"]) == 0:
        app.no_token = True
        if not app.config["ACQUIRE_SESSION"]:
            log.info("Skipping session acquisition from pixiv. Using random token.")
            t_res = "".join([chr(random.randint(97, 122)) for _ in range(33)])
            yuidb, p_ab_d_id, p_ab_id, p_ab_id_2 = (
                pixiv_session_handler._generate_ab_cookies()
            )
            app.accounts.append(
                _InstanceAccount(
                    token=t_res,
                    p_ab_d_id=p_ab_d_id,
                    p_ab_id=p_ab_id,
                    p_ab_id_2=p_ab_id_2,
                    yuid_b=yuidb,
                    csrf=None,
                    data=None,
                )
            )
        else:
            try:
                r: ClientResponse = await app.pixiv.head("", allow_redirects=True)
                r.raise_for_status()
                if phpsessid := r.cookies.get("PHPSESSID"):
                    log.info("Got initial PHPSESSID: %s", phpsessid.value)
                    t_res = phpsessid.value
                else:
                    log.warn("Failed to get PHPSESSID from pixiv. Using random.")
                    t_res = "".join([chr(random.randint(97, 122)) for _ in range(33)])
                app.accounts.append(
                    _InstanceAccount(
                        token=t_res,
                        p_ab_d_id=r.cookies["p_ab_d_id"].value,
                        p_ab_id=r.cookies["p_ab_id"].value,
                        p_ab_id_2=r.cookies["p_ab_id_2"].value,
                        yuid_b=r.cookies["yuid_b"].value,
                        csrf=None,
                        data=None,
                    )
                )
            except Exception as e:
                log.warn(
                    "Failed to acquire session from pixiv (error: %s). Using fallback token.",
                    str(e),
                )
                t_res = "".join([chr(random.randint(97, 122)) for _ in range(33)])
                yuidb, p_ab_d_id, p_ab_id, p_ab_id_2 = (
                    pixiv_session_handler._generate_ab_cookies()
                )
                app.accounts.append(
                    _InstanceAccount(
                        token=t_res,
                        p_ab_d_id=p_ab_d_id,
                        p_ab_id=p_ab_id,
                        p_ab_id_2=p_ab_id_2,
                        yuid_b=yuidb,
                        csrf=None,
                        data=None,
                    )
                )
    else:
        async with app.app_context():
            await gather(*map(_init_user, app.config["TOKEN"]))

        if len(app.accounts) == 0:
            raise RuntimeError(
                (
                    "No working accounts available to use. "
                    "Please reconfigure your configuration and check "
                    "if the token is valid and the account(s) are "
                    "not banned."
                )
            )


async def _open_browser(u: str):

    await asyncio.get_running_loop().run_in_executor(
        None,
        webbrowser.open,
        "http://" + u,
    )


async def bootstrap(app: Quart):
    init_logger(app)
    await init_clientsession(app)
    await credential_init(app)
    init_msg(app)

    if not app.config["DEBUG"] and not app.config["NO_BROWSER"]:
        for x in app.config["BINDS"]:
            if x.startswith("fd:") or x.startswith("unix:"):
                continue

            if "TERMUX_VERSION" in os.environ:
                await asyncio.create_subprocess_exec(
                    "termux-open-url", "http://" + x, stdout=subprocess.DEVNULL
                )
            else:
                asyncio.create_task(_open_browser(x))
            break
