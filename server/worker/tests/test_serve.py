import pytest
import uvicorn

from dogear_logs.setup import CONFIGURATION
from dogear_worker.serve import arguments, main


def test_the_process_listens_on_this_device_by_default() -> None:
    chosen = arguments([])

    assert (chosen.host, chosen.port, chosen.reload) == ("127.0.0.1", 8001, False)


def test_the_host_and_the_port_are_arguments() -> None:
    chosen = arguments(["--host", "dogear.internal", "--port", "9000", "--reload"])

    assert (chosen.host, chosen.port, chosen.reload) == ("dogear.internal", 9000, True)


@pytest.mark.parametrize("host", ["127.0.0.1", "::", "dogear.internal"])
def test_the_value_that_keeps_photos_stops_no_worker(
    host: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The configuration of an instance gives the value to each of its components."""
    started: list[str] = []

    def run(app: str, **_: object) -> None:
        started.append(app)

    monkeypatch.setattr(uvicorn, "run", run)
    monkeypatch.setenv("DOGEAR_KEEP_PHOTOS", "on")

    main(["--host", host])

    assert len(started) == 1


def test_the_http_server_starts_with_the_log_lines_of_the_app(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    started: list[tuple[str, dict[str, object]]] = []

    def run(app: str, **options: object) -> None:
        started.append((app, options))

    monkeypatch.setattr(uvicorn, "run", run)

    main(["--port", "9000"])

    ((app, options),) = started
    assert app == "dogear_worker.app:create_app"
    assert options["factory"] is True
    assert options["port"] == 9000
    assert options["log_config"] is CONFIGURATION
    assert options["access_log"] is False
