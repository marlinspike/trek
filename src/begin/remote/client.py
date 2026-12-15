"""A screen's end of the conversation, in Python: the model a screen in another program follows [E].

`Client` keeps what the server has told it (the hello, the catalogue, the picture rebuilt from its changes, the
news heard) and sends orders and questions. It is what tools/screen.py plays a battle with from a terminal, and
what the server's tests and pressure tests drive it with. `launch` starts a server the way a screen does: listen,
start `python -m begin --serve` with the address and a one-time password, take its call, check the password.
"""

from __future__ import annotations

import os
import socket
import subprocess
import sys
import time
from collections.abc import Sequence
from typing import Any

from .changes import apply
from .framing import Reader, frame
from .values import JSON


class ServerError(RuntimeError):
    """The server answered a request with an error."""

    def __init__(self, code: int, message: str) -> None:
        super().__init__(f"{message} ({code})")
        self.code = code


class Closed(ConnectionError):
    """The server has gone."""


class Client:
    def __init__(self, sock: socket.socket, token: str | None = None) -> None:
        self.sock = sock
        self.sock.settimeout(None)
        self.reader = Reader()
        self.token = token
        self.hello: JSON = None
        self.picture: JSON = None
        self.pictures = 0                 # picture messages taken (a slow screen's test counts them)
        self.news: list[JSON] = []        # every item heard, in order
        self.bye: str | None = None
        self.battle: JSON = None          # the battle.started notice of the battle under way, if any
        self.ended: str | None = None     # why the last battle ended for the screens
        self._next = 0
        self._replies: dict[Any, JSON] = {}
        self._inbox: list[JSON] = []

    # -------------------------------------------------------------- talking

    def notify(self, method: str, **params: Any) -> None:
        self.sock.sendall(frame({"jsonrpc": "2.0", "method": method, "params": params}))

    def call(self, method: str, timeout: float = 30.0, **params: Any) -> JSON:
        """Send a request and wait for its reply, taking in everything the server says meanwhile."""
        self._next += 1
        rid = self._next
        self.sock.sendall(frame({"jsonrpc": "2.0", "id": rid, "method": method, "params": params}))
        end = time.monotonic() + timeout
        while rid not in self._replies:
            left = end - time.monotonic()
            if left <= 0:
                raise TimeoutError(f"no reply to {method} in {timeout:g} s")
            self.pump(left)
        reply = self._replies.pop(rid)
        if "error" in reply:
            raise ServerError(reply["error"]["code"], reply["error"]["message"])
        return reply.get("result")

    def pump(self, timeout: float | None = 0.0) -> int:
        """Take in what has arrived, waiting up to `timeout` seconds for something (None: until it does).
        Returns the messages taken."""
        self.sock.settimeout(timeout)
        try:
            data = self.sock.recv(1 << 20)
        except (TimeoutError, socket.timeout, BlockingIOError):
            return 0
        finally:
            self.sock.settimeout(None)
        if not data:
            raise Closed(self.bye or "the server closed the connection")
        taken = 0
        for m in self.reader.feed(data):
            self._take(m)
            taken += 1
        return taken

    def wait_hello(self, timeout: float = 30.0) -> JSON:
        end = time.monotonic() + timeout
        while self.hello is None or (self.hello.get("battle") and self.picture is None):
            if time.monotonic() > end:
                raise TimeoutError("the server didn't say hello")
            self.pump(end - time.monotonic())
        if self.token is not None and self.hello.get("token") != self.token:
            raise ConnectionError("whatever called back doesn't know the password: not our server")
        return self.hello

    def _take(self, m: JSON) -> None:
        if "id" in m and "method" not in m:
            self._replies[m["id"]] = m
            return
        method, params = m.get("method"), m.get("params") or {}
        if method == "battle.picture":
            self.pictures += 1
            self.picture = params["full"] if "full" in params else apply(self.picture, params["changes"])
        elif method == "battle.news":
            self.news.extend(params["items"])
        elif method == "server.hello":
            self.hello = params
        elif method == "battle.started":
            self.battle, self.picture, self.ended = params, None, None
        elif method == "battle.ended":
            self.battle, self.ended = None, params.get("why")
        elif method == "server.bye":
            self.bye = params.get("why")
        self._inbox.append(m)

    def take_inbox(self) -> list[JSON]:
        out, self._inbox = self._inbox, []
        return out

    # -------------------------------------------------------------- a few conveniences

    def say(self, text: str) -> None:
        self.call("orders.say", text=text)

    def wait_battle(self, timeout: float = 30.0) -> JSON:
        """Wait for a battle begun (by `battle.start` or `tours.launch`) to send its whole picture."""
        end = time.monotonic() + timeout
        while self.battle is None or self.picture is None:
            if time.monotonic() > end:
                raise TimeoutError("no battle began")
            self.pump(end - time.monotonic())
        return self.battle

    def step(self, seconds: float) -> JSON:
        return self.call("clock.step", seconds=seconds)

    def close(self) -> None:
        try:
            self.sock.close()
        except OSError:
            pass


def launch(args: Sequence[str], *, lockstep: bool = False, env: dict[str, str] | None = None,
           timeout: float = 60.0, python: str | None = None) -> tuple[Client, subprocess.Popen[bytes]]:
    """Start a game server for the battle `args` describe (e.g. ["--preset", "dreadnought-duel"]) and take its
    call. The caller owns the process: closing the client ends it."""
    import secrets

    lsock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    lsock.bind(("127.0.0.1", 0))
    lsock.listen(1)
    lsock.settimeout(timeout)
    token = secrets.token_hex(16)
    port = lsock.getsockname()[1]
    child_env = dict(os.environ if env is None else env)
    child_env.update(BEGIN_SCREEN=f"127.0.0.1:{port}", BEGIN_TOKEN=token)
    cmd = [python or sys.executable, "-m", "begin", "--serve", *args]
    if lockstep:
        cmd.append("--lockstep")
    proc = subprocess.Popen(cmd, env=child_env, stdin=subprocess.DEVNULL)
    try:
        sock, _ = lsock.accept()
    except (TimeoutError, socket.timeout):
        proc.kill()
        raise TimeoutError("the game server never called back") from None
    finally:
        lsock.close()
    sock.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)
    client = Client(sock, token=token)
    client.wait_hello(timeout)
    return client, proc


__all__ = ["Client", "Closed", "ServerError", "launch"]
