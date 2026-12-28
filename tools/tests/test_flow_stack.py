# SPDX-License-Identifier: GPL-3.0-or-later
"""Tests for the stack that the flow tests drive."""

from __future__ import annotations

import os
import signal
import subprocess
import sys
import tempfile
import time
import unittest
from pathlib import Path

from tools import flow_stack
from tools.flow_stack import (
    ConfigurationError,
    EndRequest,
    Service,
    Settings,
    StackError,
    core_server,
    create_account,
    is_alive,
    require_free_ports,
    running,
    settings_from,
    wait_until_listening,
    watch,
    web_preview,
    worker,
)

PHRASE = "correct horse battery staple"
LOCAL_DATABASE = "postgresql+psycopg://dogear:dogear@localhost:5432/dogear"
RUN_DATABASE = "postgresql+psycopg://dogear:dogear@localhost:5432/dogear_test_1"
ENVIRONMENT = {
    "DOGEAR_DATABASE_URL": LOCAL_DATABASE,
    "DOGEAR_WORKER_URL": "http://localhost:8001",
    "DOGEAR_FLOW_PORT": "8200",
    "DOGEAR_FLOW_ACCOUNT": "Bookworm",
    "DOGEAR_FLOW_PASSWORD": PHRASE,
}
SETTINGS = settings_from(ENVIRONMENT)
SLEEP = (sys.executable, "-c", "import time; time.sleep(60)")
EXIT = (sys.executable, "-c", "raise SystemExit(3)")
# Ignores the request to end, and says in a file that it does.
DEAF = (
    sys.executable,
    "-c",
    (
        "import pathlib, signal, sys, time\n"
        "signal.signal(signal.SIGTERM, signal.SIG_IGN)\n"
        "pathlib.Path(sys.argv[1]).touch()\n"
        "time.sleep(60)\n"
    ),
)


class Configuration(unittest.TestCase):
    def test_settings_come_from_the_environment(self) -> None:
        self.assertEqual(
            SETTINGS,
            Settings(port=8200, account="Bookworm", password=PHRASE, owner=None),
        )
        self.assertEqual(settings_from({**ENVIRONMENT, "DOGEAR_FLOW_OWNER": "4242"}).owner, 4242)

    def test_missing_variable_is_named(self) -> None:
        for name in ENVIRONMENT:
            if name == "DOGEAR_WORKER_URL":
                continue
            environment = {key: value for key, value in ENVIRONMENT.items() if key != name}
            with self.assertRaisesRegex(ConfigurationError, name):
                _ = settings_from(environment)

    def test_port_that_is_no_number_is_rejected(self) -> None:
        with self.assertRaisesRegex(ConfigurationError, "DOGEAR_FLOW_PORT"):
            _ = settings_from({**ENVIRONMENT, "DOGEAR_FLOW_PORT": "http"})

    def test_core_server_and_account_use_the_database_of_the_run(self) -> None:
        for service in (
            core_server(SETTINGS, ENVIRONMENT, RUN_DATABASE),
            create_account(SETTINGS, ENVIRONMENT, RUN_DATABASE),
        ):
            self.assertEqual(service.environment["DOGEAR_DATABASE_URL"], RUN_DATABASE)
            self.assertEqual(
                service.environment["DOGEAR_WORKER_URL"],
                f"http://127.0.0.1:{SETTINGS.worker_port}",
            )

    def test_core_server_and_account_command_send_no_search_to_a_catalogue(self) -> None:
        environment = {**ENVIRONMENT, "DOGEAR_BOOK_CATALOGUE": "open_library"}
        for service in (
            core_server(SETTINGS, environment, RUN_DATABASE),
            create_account(SETTINGS, environment, RUN_DATABASE),
        ):
            self.assertEqual(service.environment["DOGEAR_BOOK_CATALOGUE"], "none")
            self.assertEqual(service.environment["DOGEAR_FALLBACK_CATALOGUE"], "none")

    def test_core_server_and_account_command_send_no_word_to_a_dictionary(self) -> None:
        environment = {**ENVIRONMENT, "DOGEAR_DICTIONARY": "wiktionary"}
        for service in (
            core_server(SETTINGS, environment, RUN_DATABASE),
            create_account(SETTINGS, environment, RUN_DATABASE),
        ):
            self.assertEqual(service.environment["DOGEAR_DICTIONARY"], "fixed")

    def test_worker_and_browser_app_get_no_database(self) -> None:
        for service in (worker(SETTINGS, ENVIRONMENT), web_preview(SETTINGS, ENVIRONMENT)):
            self.assertNotIn("DOGEAR_DATABASE_URL", service.environment)

    def test_worker_runs_the_fixed_provider(self) -> None:
        self.assertEqual(worker(SETTINGS, ENVIRONMENT).environment["DOGEAR_LLM_PROVIDER"], "fixed")

    def test_worker_runs_the_fixed_recogniser(self) -> None:
        self.assertEqual(worker(SETTINGS, ENVIRONMENT).environment["DOGEAR_RECOGNISER"], "fixed")

    def test_browser_app_reaches_the_core_server_of_the_run(self) -> None:
        service = web_preview(SETTINGS, {**ENVIRONMENT, "VITE_MOCK_API": "true"})
        self.assertEqual(
            service.environment["DOGEAR_CORE_SERVER_URL"],
            f"http://127.0.0.1:{SETTINGS.core_server_port}",
        )
        self.assertEqual(service.environment["VITE_MOCK_API"], "false")
        self.assertIn(str(SETTINGS.port), service.command)


def never() -> bool:
    return False


def always() -> bool:
    return True


class Ports(unittest.TestCase):
    def test_each_process_has_a_port_of_its_own(self) -> None:
        self.assertEqual(SETTINGS.ports, {"browser app": 8200, "core server": 8201, "worker": 8202})

    def test_free_ports_are_accepted(self) -> None:
        require_free_ports(SETTINGS.ports, listening=lambda _port: False)

    def test_port_that_something_listens_on_is_named(self) -> None:
        for name, port in SETTINGS.ports.items():
            with self.assertRaisesRegex(StackError, f"port {port} of the {name} is taken"):
                require_free_ports(
                    SETTINGS.ports, listening=lambda found, taken=port: found == taken
                )


class Waiting(unittest.TestCase):
    def test_wait_ends_when_every_port_listens(self) -> None:
        asked: list[int] = []

        def listening(port: int) -> bool:
            asked.append(port)
            return asked.count(port) > 1

        with running() as processes:
            _ = processes.start(Service("lasting", SLEEP, dict(os.environ)))
            started = wait_until_listening(
                processes, {"worker": 8202, "core server": 8201}, never, listening=listening
            )
        self.assertTrue(started)
        self.assertEqual(sorted(asked), [8201, 8201, 8202, 8202])

    def test_wait_ends_on_a_request_to_end(self) -> None:
        with running() as processes:
            started = wait_until_listening(
                processes, {"worker": 8202}, always, listening=lambda _port: False
            )
        self.assertFalse(started)

    def test_port_that_never_listens_is_named(self) -> None:
        with (
            running() as processes,
            self.assertRaisesRegex(StackError, "the worker did not start within 0 seconds"),
        ):
            _ = wait_until_listening(
                processes, {"worker": 8202}, never, listening=lambda _port: False, seconds=0
            )

    def test_process_that_exits_ends_the_wait_as_failed(self) -> None:
        with running() as processes:
            _ = processes.start(Service("leaving", EXIT, dict(os.environ)))
            with self.assertRaisesRegex(StackError, "leaving exited with status 3"):
                _ = wait_until_listening(
                    processes, {"leaving": 8202}, never, listening=lambda _port: False
                )


class Steps(unittest.TestCase):
    def test_step_runs_to_its_end_with_its_input(self) -> None:
        reads = (sys.executable, "-c", "import sys; sys.exit(sys.stdin.read() != 'phrase\\n')")
        with running() as processes:
            done = processes.complete(Service("step", reads, dict(os.environ)), never, "phrase\n")
            self.assertTrue(done)
            self.assertEqual(processes.started, [])

    def test_step_that_fails_is_named(self) -> None:
        with (
            running() as processes,
            self.assertRaisesRegex(StackError, "the step exited with status 3"),
        ):
            _ = processes.complete(Service("step", EXIT, dict(os.environ)), never)

    def test_step_ends_on_a_request_to_end(self) -> None:
        started = time.monotonic()
        with running() as processes:
            done = processes.complete(Service("step", SLEEP, dict(os.environ)), always)
            process = processes.started[0][1]
        self.assertFalse(done)
        self.assertIsNotNone(process.poll())
        self.assertLess(time.monotonic() - started, 5)


class Processes(unittest.TestCase):
    def test_processes_are_stopped_when_the_run_ends(self) -> None:
        with running() as processes:
            first = processes.start(Service("first", SLEEP, dict(os.environ)))
            second = processes.start(Service("second", SLEEP, dict(os.environ)))
            self.assertIsNone(first.poll())
        self.assertIsNotNone(first.poll())
        self.assertIsNotNone(second.poll())

    def test_processes_are_stopped_when_the_run_fails(self) -> None:
        stopped: list[subprocess.Popen[bytes]] = []
        with self.assertRaises(StackError), running() as processes:
            stopped.append(processes.start(Service("first", SLEEP, dict(os.environ))))
            raise StackError("a later step failed")
        self.assertIsNotNone(stopped[0].poll())

    def test_processes_that_ignore_the_request_share_one_deadline(self) -> None:
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        ready = [Path(directory.name) / f"ready-{number}" for number in range(3)]
        processes = flow_stack.Processes()
        started = [
            processes.start(Service("deaf", (*DEAF, str(path)), dict(os.environ))) for path in ready
        ]
        self.addCleanup(processes.stop, 0)
        deadline = time.monotonic() + 10
        while not all(path.exists() for path in ready) and time.monotonic() < deadline:
            time.sleep(0.05)
        self.assertTrue(all(path.exists() for path in ready))

        began = time.monotonic()
        processes.stop(seconds=1)

        self.assertLess(time.monotonic() - began, 2.5)
        self.assertEqual([process.poll() for process in started], [-signal.SIGKILL] * 3)

    def test_process_that_exits_ends_the_run_as_failed(self) -> None:
        with running() as processes:
            _ = processes.start(Service("lasting", SLEEP, dict(os.environ)))
            _ = processes.start(Service("leaving", EXIT, dict(os.environ)))
            with self.assertRaisesRegex(StackError, "leaving exited with status 3"):
                watch(processes, never)

    def test_run_ends_on_a_request_to_end(self) -> None:
        with running() as processes:
            _ = processes.start(Service("lasting", SLEEP, dict(os.environ)))
            watch(processes, always)


class Output(unittest.TestCase):
    def test_the_output_of_a_service_is_written_to_a_file_of_its_name(self) -> None:
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        logs = Path(directory.name) / "logs"
        prints = (sys.executable, "-c", 'print(\'{"event": "started"}\')')
        with running(logs) as processes:
            done = processes.complete(Service("core server", prints, dict(os.environ)), never)
        self.assertTrue(done)
        self.assertEqual((logs / "core-server.log").read_text(), '{"event": "started"}\n')

    def test_a_new_run_replaces_the_output_of_the_run_before(self) -> None:
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        logs = Path(directory.name)
        _ = (logs / "worker.log").write_text("the run before\n")
        silent = (sys.executable, "-c", "pass")
        with running(logs) as processes:
            _ = processes.complete(Service("worker", silent, dict(os.environ)), never)
        self.assertEqual((logs / "worker.log").read_text(), "")

    def test_the_stack_writes_below_a_directory_that_git_ignores(self) -> None:
        ignored = (flow_stack.ROOT / ".gitignore").read_text().splitlines()
        self.assertIn(f"{flow_stack.LOGS.relative_to(flow_stack.ROOT).parts[0]}/", ignored)

    def test_a_failed_run_names_where_the_output_is(self) -> None:
        self.assertIn(str(flow_stack.LOGS), flow_stack.failure(StackError("the worker exited")))


class Requests(unittest.TestCase):
    def test_signal_is_kept_as_a_request_and_interrupts_nothing(self) -> None:
        request = EndRequest()
        self.assertFalse(request.received)
        request.receive(signal.SIGTERM, None)
        request.receive(signal.SIGTERM, None)
        self.assertTrue(request.received)

    def test_run_ends_when_its_owner_is_gone(self) -> None:
        owner = subprocess.Popen(EXIT)
        _ = owner.wait()
        self.assertFalse(is_alive(owner.pid))
        self.assertTrue(is_alive(os.getpid()))


if __name__ == "__main__":
    _ = unittest.main()
