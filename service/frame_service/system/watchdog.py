"""Tells systemd that the service still works, so that a stuck service is restarted.

`aludra.service` sets `WatchdogSec=`. systemd then hands the service `WATCHDOG_USEC` and
`NOTIFY_SOCKET` and restarts it when no sign of life arrives in time. A sign is only sent
after a real round through the service: the state is put together (every lock a request
of the display takes) and the web server answers a request on this machine. A deadlock or
a hanging call there stops the signs, and systemd restarts the service.

The protocol is a datagram `WATCHDOG=1` on a Unix socket (sd_notify(3)). The standard
library is enough. Without `WATCHDOG_USEC` (development, tests) nothing runs.
"""

from __future__ import annotations

import http.client
import os
import socket
import time
from collections.abc import Callable, Mapping

from .. import journal

MICROSECONDS = 1_000_000
# Signs per period of the watchdog: one late round does not restart the service yet.
ROUNDS_PER_PERIOD = 3
OWN_ADDRESS = "127.0.0.1"


def period_s(environment: Mapping[str, str]) -> float | None:
    """Return the period systemd watches the service with, None if it does not watch it.

    systemd also names the process it watches (`WATCHDOG_PID`): a program the service starts
    inherits the variables, but is not meant.
    """
    usec = environment.get("WATCHDOG_USEC", "")
    meant = environment.get("WATCHDOG_PID", str(os.getpid())) == str(os.getpid())
    if not usec.isdigit() or int(usec) <= 0 or not meant:
        return None
    return int(usec) / MICROSECONDS


def notify(message: str, environment: Mapping[str, str]) -> bool:
    """Send one message to systemd (sd_notify). False if there is nobody to tell."""
    address = environment.get("NOTIFY_SOCKET", "")
    if not address:
        return False
    if address.startswith("@"):  # an abstract socket
        address = "\0" + address[1:]
    try:
        with socket.socket(socket.AF_UNIX, socket.SOCK_DGRAM) as channel:
            channel.connect(address)
            channel.sendall(message.encode())
    except OSError as error:
        journal.note("watchdog: tell systemd", error)
        return False
    return True


def answers(port: int, timeout_s: float) -> bool:
    """Tell whether the web server of the service answers a request on this machine."""
    connection = http.client.HTTPConnection(OWN_ADDRESS, port, timeout=timeout_s)
    try:
        connection.request("GET", "/api/v2/pairing", headers={"Host": OWN_ADDRESS})
        return connection.getresponse().status == http.HTTPStatus.OK
    except (OSError, http.client.HTTPException):
        return False
    finally:
        connection.close()


class Watchdog:
    """Sends a sign of life to systemd after every round through the service that worked."""

    def __init__(
        self,
        port: int,
        build_state: Callable[[], object],
        environment: Mapping[str, str] = os.environ,
    ) -> None:
        """Create the watchdog. `build_state` puts the state together as for a request."""
        self._port = port
        self._build_state = build_state
        self._environment = environment

    def round_works(self, timeout_s: float) -> bool:
        """Go once through the service. A call that hangs keeps this from returning at all."""
        self._build_state()
        return answers(self._port, timeout_s)

    def watch(self) -> None:
        """Send signs of life as long as the service works (background work)."""
        period = period_s(self._environment)
        if period is None:
            return  # nobody watches: nothing to do
        pause = period / ROUNDS_PER_PERIOD
        while True:
            time.sleep(pause)  # first after a pause: the web server starts after this thread
            if self.round_works(pause):
                notify("WATCHDOG=1", self._environment)
            else:
                journal.log("watchdog: the web server of the service did not answer")
