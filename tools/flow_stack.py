# SPDX-License-Identifier: GPL-3.0-or-later
"""Run the stack that the flow tests drive, for the duration of one run.

Goal: a flow test meets the real browser app, core server, PostgreSQL and
assessment worker, and a run leaves nothing behind. Only the LLM provider is
not real: the worker runs the fixed provider.

The stack has ports of its own and a database of its own on the PostgreSQL
server of ``DOGEAR_DATABASE_URL``, so it runs next to ``make run`` and never
touches the local database. The browser app is built as for production and
served by ``vite preview``, which passes ``/api`` on to the core server.

Playwright starts this module as its web server (``web/playwright.config.ts``)
and ends it with SIGTERM. The stack also ends when one of its processes
exits, and when the process that owns the run is gone. A signal is kept as a
request that each wait reads, so it interrupts no step halfway and every
process that was started is stopped.

The services write their standard output, which holds their JSON log lines,
to one file each below ``.work/flow-logs`` (git-ignored), such as
``core-server.log``. Each run replaces the files of the run before. A passing
run prints nothing of it. When the stack itself fails, the message names the
directory; after a failed flow test, read the files there.

The module runs in the environment of the project:
``uv run python -m tools.flow_stack``.
"""

from __future__ import annotations

import contextlib
import os
import signal
import socket
import subprocess
import sys
import time
from collections.abc import Callable, Generator, Mapping
from dataclasses import dataclass
from pathlib import Path
from typing import TYPE_CHECKING, BinaryIO

from dogear_adapters.postgres.migrate import DATABASE_URL_VARIABLE
from dogear_adapters.postgres.temporary import temporary_database
from dogear_api.composition import (
    BOOK_CATALOGUE_VARIABLE,
    DICTIONARY_VARIABLE,
    FALLBACK_CATALOGUE_VARIABLE,
    INSECURE_COOKIE_VARIABLE,
    WORKER_URL_VARIABLE,
)
from dogear_worker.app import (
    LLM_PROVIDER_VARIABLE,
    PAGE_READER_VARIABLE,
    RECOGNISER_VARIABLE,
)

if TYPE_CHECKING:
    from types import FrameType

ROOT = Path(__file__).resolve().parent.parent
WEB = ROOT / "web"
VITE = str(WEB / "node_modules" / ".bin" / "vite")
LOGS = ROOT / ".work" / "flow-logs"
HOST = "127.0.0.1"
ROLE = "reader"

PORT_VARIABLE = "DOGEAR_FLOW_PORT"
ACCOUNT_VARIABLE = "DOGEAR_FLOW_ACCOUNT"
OWNER_VARIABLE = "DOGEAR_FLOW_OWNER"
# web/vite.config.ts passes /api on to this address.
CORE_SERVER_URL_VARIABLE = "DOGEAR_CORE_SERVER_URL"
# web/src/main.tsx answers from the mock API when this is "true".
MOCK_API_VARIABLE = "VITE_MOCK_API"

REQUESTS_TO_END = (signal.SIGTERM, signal.SIGINT, signal.SIGHUP)
START_SECONDS = 60.0
# Playwright gives the stack 30 seconds to end (web/playwright.config.ts). Its
# processes share this part of them; the rest is for removing the database.
STOP_SECONDS = 10.0
POLL_SECONDS = 0.2

# Says whether the run has to end: at a signal, or when its owner is gone.
Ending = Callable[[], bool]
Listening = Callable[[int], bool]


class ConfigurationError(Exception):
    """The environment does not say how to run the stack."""


class StackError(Exception):
    """A part of the stack did not start, or did not last."""


@dataclass(frozen=True)
class Settings:
    # The port of the browser app. The core server and the worker take the next two.
    port: int
    account: str
    password: str
    # The process that owns the run, or None when a person started the stack.
    owner: int | None

    @property
    def core_server_port(self) -> int:
        return self.port + 1

    @property
    def worker_port(self) -> int:
        return self.port + 2

    @property
    def ports(self) -> dict[str, int]:
        return {
            "browser app": self.port,
            "core server": self.core_server_port,
            "worker": self.worker_port,
        }


@dataclass(frozen=True)
class Service:
    name: str
    command: tuple[str, ...]
    environment: dict[str, str]
    directory: Path = ROOT


def settings_from(environment: Mapping[str, str]) -> Settings:
    def required(name: str) -> str:
        value = environment.get(name, "")
        if not value:
            raise ConfigurationError(f"{name} is not set; run: make test-flows")
        return value

    def number(name: str, text: str) -> int:
        if not text.isdecimal():
            raise ConfigurationError(f"{name} is not a number: {text!r}")
        return int(text)

    _ = required(DATABASE_URL_VARIABLE)
    owner = environment.get(OWNER_VARIABLE, "")
    return Settings(
        port=number(PORT_VARIABLE, required(PORT_VARIABLE)),
        account=required(ACCOUNT_VARIABLE),
        password=required("DOGEAR_FLOW_PASSWORD"),
        owner=number(OWNER_VARIABLE, owner) if owner else None,
    )


def address(port: int) -> str:
    return f"http://{HOST}:{port}"


def without_database(environment: Mapping[str, str]) -> dict[str, str]:
    return {name: value for name, value in environment.items() if name != DATABASE_URL_VARIABLE}


def on_database(
    settings: Settings, environment: Mapping[str, str], database_url: str
) -> dict[str, str]:
    """The environment of a process that reads and writes the database of the run.

    The catalogues are none and the dictionary is fixed: a flow test needs no internet, and no
    search and no word leaves the run.
    """
    return {
        **environment,
        DATABASE_URL_VARIABLE: database_url,
        WORKER_URL_VARIABLE: address(settings.worker_port),
        BOOK_CATALOGUE_VARIABLE: "none",
        FALLBACK_CATALOGUE_VARIABLE: "none",
        DICTIONARY_VARIABLE: "fixed",
    }


def serving(package: str, port: int) -> tuple[str, ...]:
    """The command that starts a component as its container does."""
    return (sys.executable, "-m", f"{package}.serve", "--host", HOST, "--port", str(port))


def create_account(
    settings: Settings, environment: Mapping[str, str], database_url: str
) -> Service:
    command = (sys.executable, "-m", "dogear_api.cli", "create-account", settings.account, ROLE)
    return Service("account", command, on_database(settings, environment, database_url))


def core_server(settings: Settings, environment: Mapping[str, str], database_url: str) -> Service:
    command = serving("dogear_api", settings.core_server_port)
    # The stack is served without TLS, so the sign-in cookie is not marked Secure.
    served = {**on_database(settings, environment, database_url), INSECURE_COOKIE_VARIABLE: "1"}
    return Service("core server", command, served)


def worker(settings: Settings, environment: Mapping[str, str]) -> Service:
    command = serving("dogear_worker", settings.worker_port)
    fixed = {
        LLM_PROVIDER_VARIABLE: "fixed",
        RECOGNISER_VARIABLE: "fixed",
        PAGE_READER_VARIABLE: "fixed",
    }
    return Service("worker", command, {**without_database(environment), **fixed})


def web_environment(settings: Settings, environment: Mapping[str, str]) -> dict[str, str]:
    return {
        **without_database(environment),
        CORE_SERVER_URL_VARIABLE: address(settings.core_server_port),
        MOCK_API_VARIABLE: "false",
    }


def web_build(settings: Settings, environment: Mapping[str, str]) -> Service:
    command = (VITE, "build", "--logLevel", "warn")
    return Service("build of the browser app", command, web_environment(settings, environment), WEB)


def web_preview(settings: Settings, environment: Mapping[str, str]) -> Service:
    command = (VITE, "preview", "--host", HOST, "--port", str(settings.port), "--strictPort")
    return Service("browser app", command, web_environment(settings, environment), WEB)


class EndRequest:
    """A request to end the run. A signal makes it, and each wait reads it."""

    def __init__(self) -> None:
        self.received: bool = False

    def receive(self, _signal: int, _frame: FrameType | None) -> None:
        self.received = True

    def follow_signals(self) -> None:
        for number in REQUESTS_TO_END:
            _ = signal.signal(number, self.receive)


class Processes:
    def __init__(self, logs: Path | None = None) -> None:
        self.started: list[tuple[Service, subprocess.Popen[bytes]]] = []
        # The directory for the output of each process, or None to discard it.
        self.logs: Path | None = logs

    def output_file(self, service: Service) -> BinaryIO | None:
        if self.logs is None:
            return None
        self.logs.mkdir(parents=True, exist_ok=True)
        return (self.logs / f"{service.name.replace(' ', '-')}.log").open("wb")

    def start(self, service: Service, text: str = "") -> subprocess.Popen[bytes]:
        """Start a process and give it the text on its standard input."""
        try:
            output = self.output_file(service)
            try:
                process = subprocess.Popen(
                    service.command,
                    cwd=service.directory,
                    env=service.environment,
                    stdin=subprocess.PIPE if text else subprocess.DEVNULL,
                    stdout=subprocess.DEVNULL if output is None else output,
                )
            finally:
                if output is not None:
                    output.close()
        except OSError as error:
            raise StackError(f"the {service.name} cannot start: {error}") from error
        self.started.append((service, process))
        if process.stdin is not None:
            # A process that has exited takes no input. Its exit status tells why.
            with contextlib.suppress(OSError):
                _ = process.stdin.write(text.encode())
                process.stdin.close()
        return process

    def complete(self, service: Service, ending: Ending, text: str = "") -> bool:
        """Run a step of the preparation to its end. Return False when the run has to end first."""
        process = self.start(service, text)
        while process.poll() is None:
            if ending():
                return False
            time.sleep(POLL_SECONDS)
        self.started.remove((service, process))
        if process.returncode != 0:
            raise StackError(f"the {service.name} exited with status {process.returncode}")
        return True

    def check(self) -> None:
        for service, process in self.started:
            status = process.poll()
            if status is not None:
                raise StackError(f"the {service.name} exited with status {status}")

    def stop(self, seconds: float = STOP_SECONDS) -> None:
        """End every process, the last one started first, within one deadline for all."""
        for _service, process in reversed(self.started):
            process.terminate()
        deadline = time.monotonic() + seconds
        for _service, process in reversed(self.started):
            if not has_ended(process, deadline):
                process.kill()
                _ = process.wait()


def has_ended(process: subprocess.Popen[bytes], deadline: float) -> bool:
    try:
        _ = process.wait(timeout=max(0.0, deadline - time.monotonic()))
    except subprocess.TimeoutExpired:
        return False
    return True


@contextlib.contextmanager
def running(logs: Path | None = None) -> Generator[Processes, None, None]:
    """Processes that end with the block, whatever ends it."""
    processes = Processes(logs)
    try:
        yield processes
    finally:
        processes.stop()


def is_alive(process_id: int) -> bool:
    try:
        os.kill(process_id, 0)
    except ProcessLookupError:
        return False
    except PermissionError:
        # The process exists and belongs to another account of the system.
        return True
    return True


def is_listening(port: int) -> bool:
    try:
        socket.create_connection((HOST, port), timeout=POLL_SECONDS).close()
    except OSError:
        return False
    return True


def require_free_ports(ports: Mapping[str, int], listening: Listening = is_listening) -> None:
    """Fail when something listens on a port of the stack: it would answer in place of the stack."""
    for name, port in ports.items():
        if listening(port):
            raise StackError(
                f"port {port} of the {name} is taken; stop the process that listens on it"
            )


def wait_until_listening(
    processes: Processes,
    ports: Mapping[str, int],
    ending: Ending,
    listening: Listening = is_listening,
    seconds: float = START_SECONDS,
) -> bool:
    """Wait until each port listens. Return False when the run has to end first."""
    deadline = time.monotonic() + seconds
    waiting = dict(ports)
    while waiting:
        if ending():
            return False
        processes.check()
        waiting = {name: port for name, port in waiting.items() if not listening(port)}
        if waiting and time.monotonic() > deadline:
            names = " and the ".join(waiting)
            raise StackError(f"the {names} did not start within {seconds:.0f} seconds")
        if waiting:
            time.sleep(POLL_SECONDS)
    return True


def watch(processes: Processes, ending: Ending) -> None:
    """Return when the run has to end. Fail when a process of the stack exits."""
    while not ending():
        processes.check()
        time.sleep(POLL_SECONDS)


def run(settings: Settings, environment: Mapping[str, str], ending: Ending) -> None:
    require_free_ports(settings.ports)
    with temporary_database() as database_url, running(LOGS) as processes:
        account = create_account(settings, environment, database_url)
        prepared = processes.complete(
            account, ending, settings.password + "\n"
        ) and processes.complete(web_build(settings, environment), ending)
        if not prepared:
            return
        _ = processes.start(worker(settings, environment))
        _ = processes.start(core_server(settings, environment, database_url))
        backend = {name: port for name, port in settings.ports.items() if port != settings.port}
        if not wait_until_listening(processes, backend, ending):
            return
        # Last, so that a flow test that finds the browser app finds the whole stack.
        _ = processes.start(web_preview(settings, environment))
        watch(processes, ending)


def failure(error: StackError) -> str:
    return f"the stack of the flow tests failed: {error}; the output of its services is in {LOGS}"


def main() -> int:
    try:
        settings = settings_from(os.environ)
    except ConfigurationError as error:
        print(f"the stack of the flow tests cannot start: {error}", file=sys.stderr)
        return 2
    request = EndRequest()
    request.follow_signals()
    owner = settings.owner

    def ending() -> bool:
        return request.received or (owner is not None and not is_alive(owner))

    try:
        run(settings, os.environ, ending)
    except StackError as error:
        print(failure(error), file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
