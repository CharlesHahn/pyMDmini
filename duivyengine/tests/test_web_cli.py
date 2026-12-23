"""Tests for the ``die`` CLI and the FastAPI web backend."""

from __future__ import annotations

import asyncio
import json
import math
import socket
import subprocess
import sys
import time
from pathlib import Path

import httpx
import pytest
from fastapi.testclient import TestClient

from duivyengine import __version__
from duivyengine.__main__ import (
    _allowed_hosts,
    _free_port,
    _is_loopback_host,
    _parse_overrides,
    build_parser,
    main,
)
from duivyengine.web.backend.limits import (
    MAX_BODY_BYTES,
    MAX_DT,
    MAX_FRAMES,
    MAX_SAMPLES,
    MAX_SEED,
    MAX_SESSIONS,
    MAX_STEPS,
    validate_run_size,
)
from duivyengine.web.backend.server import create_app

PACKAGE_DIR = Path(__file__).resolve().parents[1]


# ---------------------------------------------------------------------------
# helpers / fixtures
# ---------------------------------------------------------------------------
def _scenario_public(scenario_id: str) -> dict:
    from duivyengine.engine import registry

    return registry.load_scenario(scenario_id).to_public_dict()


def _numeric_override(scenario_id: str = "03_bond") -> tuple[str, float]:
    public = _scenario_public(scenario_id)
    for param in public.get("parameters", []):
        value = param.get("value")
        if isinstance(value, (int, float)) and not isinstance(value, bool):
            low, high = param.get("min"), param.get("max")
            if low is not None and high is not None and high > low and value != (low + high) / 2.0:
                return param["key"], (low + high) / 2.0
            return param["key"], value
    raise AssertionError(f"scenario {scenario_id} has no numeric parameter")


def _wait_until(predicate, timeout: float = 10.0, interval: float = 0.02):
    deadline = time.monotonic() + timeout
    last = None
    while time.monotonic() < deadline:
        last = predicate()
        if last:
            return last
        time.sleep(interval)
    raise AssertionError(f"timed out waiting for condition; last={last!r}")


def _strict_json_loads(text: str):
    def _reject(constant: str):
        raise ValueError(f"invalid JSON constant: {constant}")

    return json.loads(text, parse_constant=_reject)


def _write_fake_run(
    run_dir: Path,
    *,
    scenario_id: str = "01_inertia",
    title: str = "Fake Run",
    n_frames: int = 2,
    observables=None,
    extra_run: dict | None = None,
) -> None:
    run_dir.mkdir(parents=True, exist_ok=True)
    run = {
        "run_id": run_dir.name,
        "scenario_id": scenario_id,
        "title": title,
        "status": "finished",
        "started_at": "2026-01-01T00:00:00+08:00",
        "finished_at": "2026-01-01T00:00:01+08:00",
        "steps": 10,
        "completed_steps": 10,
        "dt": 0.001,
        "seed": 42,
        "summary": {"checks": [{"label": "ok", "passed": True, "value": 0.0}]},
        "checks": [{"label": "ok", "passed": True, "value": 0.0}],
        "n_samples": 2,
        "n_frames": n_frames,
    }
    if extra_run:
        run.update(extra_run)
    (run_dir / "run.json").write_text(json.dumps(run, ensure_ascii=False), encoding="utf-8")
    obs = observables if observables is not None else [{"step": 0, "time": 0.0}, {"step": 10, "time": 0.01}]
    (run_dir / "observables.json").write_text(json.dumps(obs), encoding="utf-8")
    frames = "".join(
        f"MODEL        {index + 1}\n"
        "ATOM      1  C   MOL     1       0.000   0.000   0.000  1.00  0.00           C\n"
        "ENDMDL\n"
        for index in range(n_frames)
    )
    (run_dir / "trajectory.pdb").write_text(frames, encoding="utf-8")
    (run_dir / "run.log").write_text("fake run log\n", encoding="utf-8")


@pytest.fixture()
def runs_dir(tmp_path: Path) -> Path:
    return tmp_path / "die_runs"


@pytest.fixture()
def app(runs_dir: Path):
    return create_app(runs_dir=runs_dir, root="")


@pytest.fixture()
def client(app):
    with TestClient(app) as test_client:
        yield test_client


# ---------------------------------------------------------------------------
# CLI helpers
# ---------------------------------------------------------------------------
def test_parser_version_and_subcommands(capsys):
    parser = build_parser()
    assert parser.prog == "die"
    with pytest.raises(SystemExit) as exc:
        parser.parse_args(["--version"])
    assert exc.value.code == 0
    assert capsys.readouterr().out.strip() == f"die {__version__}"

    args = parser.parse_args(["run", "03_bond", "--steps", "5", "--set", "k=1", "--quiet"])
    assert args.command == "run"
    assert args.steps == 5 and args.sets == ["k=1"] and args.quiet
    args = parser.parse_args(["web", "--port", "9000", "--no-browser"])
    assert args.command == "web" and args.port == 9000 and args.no_browser


def test_parse_overrides_numbers_and_errors():
    parsed = _parse_overrides(["k=300000", "dt=0.001", "mode=hello", "flag=true"])
    assert parsed["k"] == 300000 and isinstance(parsed["k"], int)
    assert parsed["dt"] == 0.001 and isinstance(parsed["dt"], float)
    assert parsed["mode"] == "hello"
    assert parsed["flag"] is True
    assert _parse_overrides(None) is None
    with pytest.raises(ValueError):
        _parse_overrides(["missing_equals"])
    with pytest.raises(ValueError):
        _parse_overrides(["=1"])


def test_loopback_and_allowed_hosts_helpers():
    for host in ("127.0.0.1", "127.0.0.2", "localhost", "LOCALHOST", "::1"):
        assert _is_loopback_host(host), host
    for host in ("0.0.0.0", "::", "192.168.1.20", "example.com"):
        assert not _is_loopback_host(host), host
    hosts = _allowed_hosts("127.0.0.1")
    assert "127.0.0.1" in hosts and "localhost" in hosts and "::1" in hosts
    hosts = _allowed_hosts("my-host.local")
    assert "my-host.local" in hosts
    assert "0.0.0.0" not in _allowed_hosts("0.0.0.0")
    assert len(hosts) == len(set(hosts))


def test_free_port_returns_free_port_and_advances_when_busy():
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as probe:
        probe.bind(("127.0.0.1", 0))
        free_port = probe.getsockname()[1]
    assert _free_port("127.0.0.1", free_port) == free_port

    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as busy:
        busy.bind(("127.0.0.1", 0))
        busy.listen(1)
        busy_port = busy.getsockname()[1]
        found = _free_port("127.0.0.1", busy_port, tries=10)
        assert found != busy_port
        assert busy_port < found <= min(65535, busy_port + 9)
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as check:
            check.bind(("127.0.0.1", found))


def test_cli_version_subprocess():
    result = subprocess.run(
        [sys.executable, "-B", "-m", "duivyengine", "--version"],
        capture_output=True,
        text=True,
        cwd=str(PACKAGE_DIR),
    )
    assert result.returncode == 0
    assert result.stdout.strip() == f"die {__version__}"


# ---------------------------------------------------------------------------
# CLI commands
# ---------------------------------------------------------------------------
def test_cli_list(capsys):
    assert main(["list"]) == 0
    out = capsys.readouterr().out
    assert "ID" in out and "TITLE" in out
    for scenario_id in ("01_inertia", "03_bond", "06_lj_nve"):
        assert scenario_id in out


def test_cli_info(capsys):
    assert main(["info", "03_bond"]) == 0
    out = capsys.readouterr().out
    assert "03_bond" in out
    assert "Parameters (" in out
    assert "Observables (" in out
    assert "Run defaults:" in out
    assert "steps:" in out and "ensemble:" in out
    assert "Checks (" in out


def test_cli_info_unknown_scenario_errors(capsys):
    with pytest.raises(SystemExit) as exc:
        main(["info", "no_such_scenario"])
    assert exc.value.code not in (0, None)
    assert "error:" in str(exc.value)


def test_cli_run_writes_outputs_and_prints_summary(tmp_path: Path, capsys):
    key, value = _numeric_override("03_bond")
    out_dir = tmp_path / "bond_run"
    rc = main(
        [
            "run",
            "03_bond",
            "-o",
            str(out_dir),
            "--steps",
            "25",
            "--seed",
            "7",
            "--set",
            f"{key}={value}",
        ]
    )
    assert rc == 0
    out = capsys.readouterr().out
    assert "progress:" in out
    assert "Summary:" in out
    assert "Output:" in out
    for name in ("run.json", "trajectory.pdb", "observables.json", "run.log"):
        assert (out_dir / name).is_file(), name
    run = json.loads((out_dir / "run.json").read_text(encoding="utf-8"))
    assert run["scenario_id"] == "03_bond"
    assert run["status"] == "finished"
    assert run["steps"] == 25
    observables = json.loads((out_dir / "observables.json").read_text(encoding="utf-8"))
    assert isinstance(observables, list) and observables
    assert "MODEL" in (out_dir / "trajectory.pdb").read_text(encoding="utf-8")


def test_cli_run_quiet_and_default_output_dir(tmp_path: Path, monkeypatch, capsys):
    monkeypatch.chdir(tmp_path)
    rc = main(["run", "01_inertia", "--steps", "5", "--quiet"])
    assert rc == 0
    out = capsys.readouterr().out
    assert "progress:" not in out
    assert "Output:" in out
    runs = list((tmp_path / "die_runs").glob("01_inertia-*"))
    assert len(runs) == 1
    assert (runs[0] / "run.json").is_file()
    run = json.loads((runs[0] / "run.json").read_text(encoding="utf-8"))
    assert run["scenario_id"] == "01_inertia"


def test_cli_run_errors(tmp_path: Path, monkeypatch, capsys):
    with pytest.raises(SystemExit) as exc:
        main(["run", "no_such_scenario", "-o", str(tmp_path / "x")])
    assert exc.value.code not in (0, None)
    assert "error:" in str(exc.value)

    with pytest.raises(SystemExit) as exc:
        main(["run", "01_inertia", "-o", str(tmp_path / "y"), "--set", "badvalue"])
    assert exc.value.code not in (0, None)
    assert "error:" in str(exc.value)

    with pytest.raises(SystemExit) as exc:
        main(["run", "01_inertia", "-o", str(tmp_path / "z"), "--steps", "0"])
    assert exc.value.code not in (0, None)
    assert "error:" in str(exc.value)

    with pytest.raises(SystemExit) as exc:
        main(["run", "03_bond", "-o", str(tmp_path / "w"), "--set", "unknown_key=1"])
    assert exc.value.code not in (0, None)


def test_cli_run_frame_stride_and_nstxout_alias(tmp_path: Path, capsys):
    out_dir = tmp_path / "frame_stride"
    rc = main(
        [
            "run",
            "03_bond",
            "-o",
            str(out_dir),
            "--steps",
            "20",
            "--frame-stride",
            "5",
            "--quiet",
        ]
    )
    assert rc == 0
    run = json.loads((out_dir / "run.json").read_text(encoding="utf-8"))
    assert run["steps"] == 20
    assert run["frame_stride"] == 5 and run["sample_stride"] == 5
    assert run["n_frames"] == run["n_samples"] == 5
    assert (out_dir / "trajectory.pdb").read_text(encoding="utf-8").count("ENDMDL") == 5

    alias_dir = tmp_path / "nstxout"
    rc = main(
        [
            "run",
            "03_bond",
            "-o",
            str(alias_dir),
            "--steps",
            "20",
            "--nstxout",
            "4",
            "--quiet",
        ]
    )
    assert rc == 0
    run_alias = json.loads((alias_dir / "run.json").read_text(encoding="utf-8"))
    assert run_alias["frame_stride"] == 4 and run_alias["n_frames"] == 6

    for bad_stride in ("0", "-2"):
        with pytest.raises(SystemExit) as exc:
            main(
                [
                    "run",
                    "03_bond",
                    "-o",
                    str(tmp_path / f"bad_{bad_stride}"),
                    "--steps",
                    "20",
                    "--frame-stride",
                    bad_stride,
                ]
            )
        assert exc.value.code not in (0, None)


def test_cli_validate(capsys):
    assert main(["validate"]) == 0
    out = capsys.readouterr().out
    assert "scenarios checked:" in out
    assert "errors: 0" in out
    assert "OK: content valid" in out


def test_cli_validate_invalid_target(tmp_path: Path, capsys):
    with pytest.raises(SystemExit) as exc:
        main(["validate", str(tmp_path / "definitely_missing_content")])
    assert exc.value.code not in (0, None)
    captured = capsys.readouterr()
    combined = captured.out + captured.err + str(exc.value)
    assert "error" in combined.lower() or "fail" in combined.lower()
    assert str(tmp_path) not in captured.out


# ---------------------------------------------------------------------------
# CLI `die web`
# ---------------------------------------------------------------------------
def test_cli_web_local_banner_port_advance_and_browser(tmp_path: Path, monkeypatch, capsys):
    import uvicorn

    import duivyengine.__main__ as cli

    calls: dict = {}

    def fake_run(application, **kwargs):
        calls["app"] = application
        calls.update(kwargs)

    scheduled: list[tuple] = []
    monkeypatch.setattr(uvicorn, "run", fake_run)
    monkeypatch.setattr(
        cli,
        "_schedule_browser_open",
        lambda url, host, port, timeout=5.0: scheduled.append((url, host, port)),
    )

    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as busy:
        busy.bind(("127.0.0.1", 0))
        busy.listen(1)
        busy_port = busy.getsockname()[1]
        rc = main(
            [
                "web",
                "--host",
                "127.0.0.1",
                "--port",
                str(busy_port),
                "--root",
                str(tmp_path),
                "--runs-dir",
                str(tmp_path / "runs"),
                "--no-browser",
            ]
        )
        assert rc == 0
        out = capsys.readouterr().out
        called_port = calls["port"]
        assert called_port != busy_port
        assert busy_port < called_port <= min(65535, busy_port + 9)
        assert f"http://127.0.0.1:{called_port}" in out
        assert str(tmp_path / "runs") in out
        assert "root:" in out and "runs dir:" in out
        assert "token: (none)" in out
        assert "Ctrl+C" in out
        assert calls["host"] == "127.0.0.1"
        assert calls["log_level"] == "warning"
        assert calls["app"] is not None
        assert scheduled == []

    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as probe:
        probe.bind(("127.0.0.1", 0))
        free_port = probe.getsockname()[1]
    calls.clear()
    rc = main(
        [
            "web",
            "--host",
            "127.0.0.1",
            "--port",
            str(free_port),
            "--token",
            "local-secret",
            "--root",
            str(tmp_path),
            "--runs-dir",
            str(tmp_path / "runs"),
        ]
    )
    assert rc == 0
    out = capsys.readouterr().out
    assert "token: local-secret" in out
    assert "?token=local-secret" in out
    assert len(scheduled) == 1
    assert scheduled[0][0].endswith("?token=local-secret")
    assert scheduled[0][1] == "127.0.0.1"
    assert calls["app"].state.token == "local-secret"


def test_cli_web_non_loopback_auto_generates_token(tmp_path: Path, monkeypatch, capsys):
    import re

    import uvicorn

    import duivyengine.__main__ as cli

    calls: dict = {}

    def fake_run(application, **kwargs):
        calls["app"] = application
        calls.update(kwargs)

    opened: list[str] = []
    monkeypatch.setattr(uvicorn, "run", fake_run)
    monkeypatch.setattr(cli, "_open_browser", lambda url: opened.append(url))

    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as probe:
        probe.bind(("0.0.0.0", 0))
        free_port = probe.getsockname()[1]
    rc = main(
        [
            "web",
            "--host",
            "0.0.0.0",
            "--port",
            str(free_port),
            "--runs-dir",
            str(tmp_path / "runs"),
        ]
    )
    assert rc == 0
    out = capsys.readouterr().out
    match = re.search(r"token:\s+(\S+)", out)
    assert match is not None
    generated = match.group(1)
    assert generated and generated != "(none)"
    assert f"?token={generated}" in out
    assert "root:" in out and str(Path.cwd()) in out
    assert opened == []
    assert calls["app"].state.token == generated
    assert calls["host"] == "0.0.0.0"


# ---------------------------------------------------------------------------
# Web pages and API basics
# ---------------------------------------------------------------------------
def test_health_endpoint(client):
    response = client.get("/api/health")
    assert response.status_code == 200
    assert response.json() == {"status": "ok", "version": __version__}


def test_scenarios_endpoint(client):
    response = client.get("/api/scenarios")
    assert response.status_code == 200
    scenarios = response.json()["scenarios"]
    ids = [scenario["id"] for scenario in scenarios]
    assert "01_inertia" in ids and "03_bond" in ids
    inertia = next(scenario for scenario in scenarios if scenario["id"] == "01_inertia")
    for key in ("id", "title", "summary", "category", "difficulty", "order", "parameters", "observables", "run"):
        assert key in inertia, key


def test_index_page(client, app):
    response = client.get("/")
    assert response.status_code == 200
    assert "text/html" in response.headers["content-type"]
    assert "DuIvyEngine" in response.text
    lessons = app.state.catalog.lessons
    assert lessons
    assert any(lesson["title"] in response.text or lesson["id"] in response.text for lesson in lessons)


def test_lesson_page_and_404(client, app):
    lessons = app.state.catalog.lessons
    assert lessons
    lesson = lessons[0]
    response = client.get(f"/lesson/{lesson['id']}")
    assert response.status_code == 200
    assert "text/html" in response.headers["content-type"]
    assert lesson["title"] in response.text
    assert "DuIvyEngine" in response.text
    scenario_id = lesson.get("scenario_id") or lesson["id"]
    assert scenario_id in response.text

    missing = client.get("/lesson/not_a_real_lesson")
    assert missing.status_code == 404
    assert "text/html" in missing.headers["content-type"]
    assert "DuIvyEngine" in missing.text


def test_error_responses_html_and_json(client):
    page = client.get("/results/no_such_run")
    assert page.status_code == 404
    assert "text/html" in page.headers["content-type"]
    assert "DuIvyEngine" in page.text

    api = client.get("/api/does-not-exist")
    assert api.status_code == 404
    assert "application/json" in api.headers["content-type"]
    assert api.json()["detail"]


def test_security_headers(client):
    for path in ("/", "/api/health", "/results/no_such_run", "/api/does-not-exist"):
        response = client.get(path)
        assert response.headers.get("x-content-type-options") == "nosniff", path
        assert response.headers.get("x-frame-options") == "DENY", path
        assert response.headers.get("referrer-policy") == "no-referrer", path


def test_static_files_served(client):
    for name in (
        "app.css",
        "app.js",
        "lesson.js",
        "results.js",
        "viewer.js",
        "charts.js",
        "vendor/molstar.js",
        "vendor/molstar.css",
        "vendor/MOLSTAR_LICENSE.txt",
    ):
        response = client.get(f"/static/{name}")
        assert response.status_code == 200, name
        assert len(response.content) > 0


def test_invalid_query_types_return_400_json(client):
    session_id = client.post(
        "/api/sessions", json={"scenario_id": "01_inertia", "steps": 2}
    ).json()["session_id"]
    response = client.get(f"/api/sessions/{session_id}/state", params={"since_sample": "abc"})
    assert response.status_code == 400
    assert "application/json" in response.headers["content-type"]
    assert "detail" in response.json()
    response = client.get(f"/api/sessions/{session_id}/frame/not-an-int")
    assert response.status_code == 400
    assert "detail" in response.json()


# ---------------------------------------------------------------------------
# Sessions
# ---------------------------------------------------------------------------
def test_session_lifecycle_finish_persist_results_and_cursors(client, app, runs_dir: Path):
    scenarios = client.get("/api/scenarios").json()["scenarios"]
    bond = next(scenario for scenario in scenarios if scenario["id"] == "03_bond")
    run_defaults = bond["run"]
    frame_stride = int(run_defaults.get("frame_stride") or 50)
    sample_stride = int(run_defaults.get("sample_stride") or 10)
    steps = max(frame_stride * 2, sample_stride * 2, 20)

    response = client.post(
        "/api/sessions",
        json={"scenario_id": "03_bond", "steps": steps, "seed": 3, "demo_fps": 0},
    )
    assert response.status_code == 200
    payload = response.json()
    session_id = payload["session_id"]
    assert payload["total_steps"] == steps
    assert payload["frame_stride"] == frame_stride
    expected_total_frames = 1 + math.ceil(steps / frame_stride)
    assert payload["total_frames"] == expected_total_frames
    assert payload["demo_fps"] == 0

    state = client.get(f"/api/sessions/{session_id}/state").json()
    assert state["session_id"] == session_id
    assert state["status"] == "ready"
    assert state["step"] == 0 and state["total_steps"] == steps
    assert len(state["samples"]) == 1
    assert state["frame_index"] == 0 and state["frame_count"] == 1
    assert state["total_frames"] == expected_total_frames
    assert state["frame_stride"] == frame_stride
    assert state["demo_fps"] == 0
    assert state["summary"] is None and state["run_id"] is None and state["error"] is None
    assert isinstance(state["logs"], list) and isinstance(state["stage_trace"], list)

    frame0 = client.get(f"/api/sessions/{session_id}/frame/0")
    assert frame0.status_code == 200
    assert frame0.headers["content-type"].startswith("text/plain")
    assert "MODEL" in frame0.text and "ATOM" in frame0.text
    assert client.get(f"/api/sessions/{session_id}/frame/1").status_code == 404
    assert client.get(f"/api/sessions/{session_id}/frame/99").status_code == 404

    assert client.post(f"/api/sessions/{session_id}/control", json={"action": "start"}).json() == {"ok": True}
    final_state = _wait_until(
        lambda: (lambda current: current if current["status"] in ("finished", "error") else None)(
            client.get(f"/api/sessions/{session_id}/state").json()
        )
    )
    assert final_state["status"] == "finished", final_state.get("error")
    assert final_state["step"] == steps
    assert final_state["error"] is None
    assert isinstance(final_state["summary"], dict)
    assert "checks" in final_state["summary"]
    run_id = final_state["run_id"]
    assert run_id
    assert final_state["frame_count"] == expected_total_frames
    assert final_state["total_frames"] == expected_total_frames
    assert final_state["frame_index"] == final_state["frame_count"] - 1
    assert len(final_state["samples"]) == final_state["frame_count"]

    # samples cursor
    full_samples = len(final_state["samples"])
    tail = client.get(
        f"/api/sessions/{session_id}/state",
        params={"since_sample": full_samples - 1},
    ).json()
    assert len(tail["samples"]) == 1
    assert tail["samples"][0] == final_state["samples"][-1]
    empty = client.get(
        f"/api/sessions/{session_id}/state",
        params={"since_sample": full_samples},
    ).json()
    assert empty["samples"] == []
    # logs cursor
    full_logs = len(final_state["logs"])
    assert full_logs > 0
    log_tail = client.get(
        f"/api/sessions/{session_id}/state",
        params={"since_log": full_logs - 1},
    ).json()
    assert len(log_tail["logs"]) == 1
    assert log_tail["logs"][0]["seq"] == full_logs - 1

    run_dir = runs_dir / run_id
    for name in ("run.json", "observables.json", "trajectory.pdb", "run.log"):
        assert (run_dir / name).is_file(), name
    run_json = _strict_json_loads((run_dir / "run.json").read_text(encoding="utf-8"))
    _strict_json_loads((run_dir / "observables.json").read_text(encoding="utf-8"))
    _strict_json_loads(client.get(f"/api/sessions/{session_id}/state").text)
    assert run_json["run_id"] == run_id
    assert run_json["scenario_id"] == "03_bond"
    assert run_json["status"] == "finished"
    assert run_json["steps"] == steps
    assert run_json["n_frames"] == expected_total_frames
    assert run_json["n_samples"] == expected_total_frames
    observables_data = _strict_json_loads(
        (run_dir / "observables.json").read_text(encoding="utf-8")
    )
    assert len(observables_data) == expected_total_frames
    assert (run_dir / "trajectory.pdb").read_text(encoding="utf-8").count("ENDMDL") == expected_total_frames

    recent_ids = [item["run_id"] for item in app.state.manager.list_recent_runs()]
    assert run_id in recent_ids

    page = client.get(f"/results/{run_id}")
    assert page.status_code == 200
    assert "DuIvyEngine" in page.text
    assert run_id in page.text or bond["title"] in page.text

    data_response = client.get(f"/api/runs/{run_id}/data")
    assert data_response.status_code == 200
    data = data_response.json()
    assert data["run"]["run_id"] == run_id
    assert data["run"]["scenario_id"] == "03_bond"
    assert isinstance(data["observables"], list)
    assert len(data["observables"]) == expected_total_frames
    assert data["n_frames"] == final_state["frame_count"] == expected_total_frames

    run_frame = client.get(f"/api/runs/{run_id}/frame/0")
    assert run_frame.status_code == 200
    assert run_frame.headers["content-type"].startswith("text/plain")
    assert "ATOM" in run_frame.text
    assert client.get(f"/api/runs/{run_id}/frame/999999").status_code == 404

    download = client.get(f"/api/runs/{run_id}/download/run.json")
    assert download.status_code == 200
    assert "attachment" in download.headers.get("content-disposition", "")
    assert json.loads(download.text)["run_id"] == run_id
    for name in ("observables.json", "trajectory.pdb", "run.log"):
        assert client.get(f"/api/runs/{run_id}/download/{name}").status_code == 200, name
    assert client.get(f"/api/runs/{run_id}/download/evil.txt").status_code in (400, 403, 404)
    assert client.get(f"/api/runs/{run_id}/download/%2e%2e%2frun.json").status_code in (400, 403, 404)
    assert client.get("/api/runs/no_such_run/data").status_code == 404
    assert client.get("/api/runs/no_such_run/frame/0").status_code == 404
    assert client.get("/api/runs/no_such_run/download/run.json").status_code == 404


def test_session_control_step_reset_stop(client):
    scenario = _scenario_public("01_inertia")
    stride = int(scenario["run"]["frame_stride"])
    steps = stride * 2 + 5
    expected_frames = 1 + math.ceil(steps / stride)
    assert expected_frames == 4

    created = client.post(
        "/api/sessions",
        json={"scenario_id": "01_inertia", "steps": steps, "seed": 1, "demo_fps": 0},
    )
    assert created.status_code == 200
    payload = created.json()
    session_id = payload["session_id"]
    assert payload["total_frames"] == expected_frames
    assert payload["frame_stride"] == stride
    assert payload["demo_fps"] == 0

    # One `step` action advances exactly one display frame.
    response = client.post(f"/api/sessions/{session_id}/control", json={"action": "step"})
    assert response.status_code == 200 and response.json() == {"ok": True}
    state = client.get(f"/api/sessions/{session_id}/state").json()
    assert state["status"] == "paused" and state["step"] == stride
    assert state["frame_index"] == 1 and state["frame_count"] == 2
    assert len(state["samples"]) == 2
    assert isinstance(state["stage_trace"], list) and state["stage_trace"]
    stage_names = [event.get("stage") for event in state["stage_trace"] if isinstance(event, dict)]
    assert any(name in ("neighbor_list", "force_eval", "half_kick_1", "drift", "half_kick_2") for name in stage_names)

    assert client.post(f"/api/sessions/{session_id}/control", json={"action": "step"}).status_code == 200
    state = client.get(f"/api/sessions/{session_id}/state").json()
    assert state["status"] == "paused" and state["step"] == stride * 2
    assert state["frame_index"] == 2 and state["frame_count"] == 3
    assert len(state["samples"]) == 3

    sample_count = len(state["samples"])
    assert client.get(
        f"/api/sessions/{session_id}/state", params={"since_sample": sample_count}
    ).json()["samples"] == []

    # reset restores the initial ready state and clears logs
    epoch_before = state["epoch"]
    response = client.post(f"/api/sessions/{session_id}/control", json={"action": "reset"})
    assert response.status_code == 200 and response.json() == {"ok": True}
    state = client.get(f"/api/sessions/{session_id}/state").json()
    assert state["status"] == "ready" and state["step"] == 0
    assert state["epoch"] == epoch_before + 1
    assert len(state["samples"]) == 1 and state["samples"][0]["step"] == 0
    assert state["frame_index"] == 0 and state["frame_count"] == 1
    assert state["logs"] == []
    assert state["stage_trace"] == []
    assert state["summary"] is None and state["run_id"] is None and state["error"] is None

    # reset clears the log cursor so a client can restart from 0
    assert client.post(f"/api/sessions/{session_id}/control", json={"action": "step"}).status_code == 200
    state = client.get(f"/api/sessions/{session_id}/state", params={"since_log": 0}).json()
    assert len(state["logs"]) == 1 and state["logs"][0]["seq"] == 0

    # Reset and step through to the final partial frame: it completes and persists.
    assert client.post(f"/api/sessions/{session_id}/control", json={"action": "reset"}).status_code == 200
    assert client.post(f"/api/sessions/{session_id}/control", json={"action": "step"}).status_code == 200
    state = client.get(f"/api/sessions/{session_id}/state").json()
    assert state["status"] == "paused" and state["step"] == stride and state["frame_index"] == 1
    assert client.post(f"/api/sessions/{session_id}/control", json={"action": "step"}).status_code == 200
    state = client.get(f"/api/sessions/{session_id}/state").json()
    assert state["status"] == "paused" and state["step"] == stride * 2 and state["frame_index"] == 2
    assert client.post(f"/api/sessions/{session_id}/control", json={"action": "step"}).status_code == 200
    state = client.get(f"/api/sessions/{session_id}/state").json()
    assert state["status"] == "finished"
    assert state["step"] == steps
    assert state["frame_index"] == expected_frames - 1
    assert state["frame_count"] == expected_frames
    assert len(state["samples"]) == expected_frames
    assert state["run_id"] and isinstance(state["summary"], dict)
    assert state["error"] is None
    assert client.post(f"/api/sessions/{session_id}/control", json={"action": "stop"}).status_code == 400
    assert client.post(f"/api/sessions/{session_id}/control", json={"action": "step"}).status_code == 400

    # reset after finished -> ready; stop from ready -> cancelled; terminal needs reset
    assert client.post(f"/api/sessions/{session_id}/control", json={"action": "reset"}).status_code == 200
    assert client.get(f"/api/sessions/{session_id}/state").json()["status"] == "ready"
    assert client.post(f"/api/sessions/{session_id}/control", json={"action": "stop"}).status_code == 200
    state = client.get(f"/api/sessions/{session_id}/state").json()
    assert state["status"] == "cancelled"
    response = client.post(f"/api/sessions/{session_id}/control", json={"action": "start"})
    assert response.status_code == 400 and "detail" in response.json()
    assert client.post(f"/api/sessions/{session_id}/control", json={"action": "reset"}).status_code == 200
    assert client.get(f"/api/sessions/{session_id}/state").json()["status"] == "ready"


def test_session_pause_resume_stop(client):
    scenario = _scenario_public("01_inertia")
    stride = int(scenario["run"]["frame_stride"])
    steps = stride * 10
    response = client.post(
        "/api/sessions",
        json={"scenario_id": "01_inertia", "steps": steps, "seed": 2, "demo_fps": 1},
    )
    assert response.status_code == 200
    session_id = response.json()["session_id"]
    assert response.json()["total_frames"] == 11
    assert response.json()["demo_fps"] == 1
    assert client.post(f"/api/sessions/{session_id}/control", json={"action": "start"}).status_code == 200
    paused = client.post(f"/api/sessions/{session_id}/control", json={"action": "pause"})
    assert paused.status_code == 200, paused.text
    state = client.get(f"/api/sessions/{session_id}/state").json()
    assert state["status"] == "paused"
    paused_step = state["step"]
    paused_frames = state["frame_count"]
    time.sleep(0.03)
    state_after_wait = client.get(f"/api/sessions/{session_id}/state").json()
    assert state_after_wait["status"] == "paused"
    assert state_after_wait["step"] == paused_step
    assert state_after_wait["frame_count"] == paused_frames

    # Resume resets the pacing deadline: the next frame appears immediately even at 1 fps.
    resume_started = time.monotonic()
    assert client.post(f"/api/sessions/{session_id}/control", json={"action": "resume"}).status_code == 200
    advanced = _wait_until(
        lambda: (lambda s: s if s["step"] > paused_step else None)(
            client.get(f"/api/sessions/{session_id}/state").json()
        ),
        timeout=2.0,
    )
    assert advanced["status"] == "running"
    assert advanced["step"] == stride
    assert advanced["frame_index"] == 1 and advanced["frame_count"] == 2
    assert len(advanced["samples"]) == 2
    assert time.monotonic() - resume_started < 0.5
    stop = client.post(f"/api/sessions/{session_id}/control", json={"action": "stop"})
    assert stop.status_code == 200
    state = client.get(f"/api/sessions/{session_id}/state").json()
    assert state["status"] == "cancelled"
    cancelled_step = state["step"]
    time.sleep(0.03)
    state_later = client.get(f"/api/sessions/{session_id}/state").json()
    assert state_later["status"] == "cancelled"
    assert state_later["step"] == cancelled_step


def test_session_valid_parameter_override(client):
    key, value = _numeric_override("03_bond")
    response = client.post(
        "/api/sessions",
        json={"scenario_id": "03_bond", "parameters": {key: value}, "steps": 2},
    )
    assert response.status_code == 200, response.text
    session_id = response.json()["session_id"]
    assert client.get(f"/api/sessions/{session_id}/state").json()["status"] == "ready"


def test_session_invalid_requests(client):
    key, _ = _numeric_override("03_bond")
    public = _scenario_public("03_bond")
    param = next(item for item in public["parameters"] if item["key"] == key)
    if param.get("max") is not None:
        bad_value = param["max"] + 1e6
    elif param.get("min") is not None:
        bad_value = param["min"] - 1e6
    else:
        bad_value = "not-a-number"

    cases = [
        {"scenario_id": "03_bond", "parameters": {key: bad_value}},
        {"scenario_id": "03_bond", "parameters": {key: "abc"}},
        {"scenario_id": "03_bond", "parameters": {"definitely_unknown_key": 1}},
        {"scenario_id": "03_bond", "parameters": [1, 2]},
        {"scenario_id": "03_bond", "steps": 0},
        {"scenario_id": "03_bond", "steps": "ten"},
        {"scenario_id": "03_bond", "dt": 0},
        {"scenario_id": "03_bond", "dt": -0.001},
        {"scenario_id": "03_bond", "dt": "small"},
        {"scenario_id": "03_bond", "seed": "x"},
        {"scenario_id": "03_bond", "frame_stride": 0},
        {"scenario_id": "03_bond", "frame_stride": -5},
        {"scenario_id": "03_bond", "frame_stride": "5"},
        {"scenario_id": "03_bond", "frame_stride": 2.5},
        {"scenario_id": "03_bond", "frame_stride": True},
        {"scenario_id": "03_bond", "frame_stride": MAX_STEPS + 1},
        {"scenario_id": "03_bond", "steps": MAX_FRAMES, "frame_stride": 1},
        {"scenario_id": ""},
        {},
    ]
    for body in cases:
        response = client.post("/api/sessions", json=body)
        assert response.status_code == 400, (body, response.status_code, response.text)
        assert "detail" in response.json()

    response = client.post("/api/sessions", content="not json", headers={"content-type": "application/json"})
    assert response.status_code == 400 and "detail" in response.json()

    response = client.post("/api/sessions", json={"scenario_id": "no_such_scenario"})
    assert response.status_code == 404 and "detail" in response.json()

    assert client.get("/api/sessions/no_such_session/state").status_code == 404
    assert client.post("/api/sessions/no_such_session/control", json={"action": "start"}).status_code == 404

    session_id = client.post(
        "/api/sessions", json={"scenario_id": "01_inertia", "steps": 2}
    ).json()["session_id"]
    for body in ({"action": "explode"}, {"action": ""}, {}):
        response = client.post(f"/api/sessions/{session_id}/control", json=body)
        assert response.status_code == 400 and "detail" in response.json()
    # pause/resume are rejected while the session is still ready
    response = client.post(f"/api/sessions/{session_id}/control", json={"action": "pause"})
    assert response.status_code == 400
    response = client.post(f"/api/sessions/{session_id}/control", json={"action": "resume"})
    assert response.status_code == 400
    assert client.get(f"/api/sessions/{session_id}/frame/-1").status_code == 404
    assert client.get(f"/api/sessions/{session_id}/frame/5").status_code == 404
    response = client.get("/api/sessions/no_such_session/frame/0")
    assert response.status_code == 404


# ---------------------------------------------------------------------------
# Security
# ---------------------------------------------------------------------------
def test_token_auth(tmp_path: Path):
    app = create_app(runs_dir=tmp_path / "runs", root="", token="secret-token")
    with TestClient(app) as client:
        response = client.get("/api/health")
        assert response.status_code == 401
        assert response.json()["detail"] == "token required"

        assert client.get("/api/health", params={"token": "wrong"}).status_code == 401
        page = client.get("/")
        assert page.status_code == 401
        assert "text/html" in page.headers["content-type"]
        assert "DuIvyEngine" in page.text

        ok = client.get("/api/health", params={"token": "secret-token"})
        assert ok.status_code == 200
        assert ok.json()["status"] == "ok"
        assert client.cookies.get("die_token") == "secret-token"

        # cookie keeps the session authenticated without the query parameter
        assert client.get("/api/health").status_code == 200
        assert client.get("/api/scenarios").status_code == 200
        assert client.get("/").status_code == 200

        with TestClient(app) as fresh:
            assert fresh.get("/api/scenarios").status_code == 401
            assert fresh.get("/api/health", params={"token": "secret-token"}).status_code == 200
            assert fresh.get("/api/health").status_code == 200

        with TestClient(app) as post_fresh:
            assert (
                post_fresh.post(
                    "/api/sessions", json={"scenario_id": "01_inertia", "steps": 1}
                ).status_code
                == 401
            )
            created = post_fresh.post(
                "/api/sessions",
                json={"scenario_id": "01_inertia", "steps": 1},
                params={"token": "secret-token"},
            )
            assert created.status_code == 200
            session_id = created.json()["session_id"]
            assert post_fresh.post(f"/api/sessions/{session_id}/close").status_code == 200


def test_host_guard(tmp_path: Path):
    app = create_app(runs_dir=tmp_path / "runs", root="", allowed_hosts=["localhost", "127.0.0.1"])
    with TestClient(app) as client:
        assert client.get("/api/health").status_code == 403
        assert client.get("/api/health", headers={"host": "evil.example"}).status_code == 403
        page = client.get("/", headers={"host": "evil.example"})
        assert page.status_code == 403
        assert page.headers.get("x-frame-options") == "DENY"
    with TestClient(app, base_url="http://localhost:9000") as client:
        assert client.get("/api/health").status_code == 200
        assert client.get("/").status_code == 200
        assert client.get("/api/health", headers={"host": "localhost"}).status_code == 200
        assert client.get("/api/health", headers={"host": "127.0.0.1:9000"}).status_code == 200
        assert client.get("/api/health", headers={"host": "evil.example:9000"}).status_code == 403


def test_token_and_host_guard_together(tmp_path: Path):
    app = create_app(
        runs_dir=tmp_path / "runs",
        root="",
        token="tok",
        allowed_hosts=["testserver"],
    )
    with TestClient(app) as client:
        # bad host is rejected before token handling
        assert client.get("/api/health", headers={"host": "evil.example"}).status_code == 403
        assert client.get("/api/health").status_code == 401
        assert client.get("/api/health", params={"token": "tok"}).status_code == 200


# ---------------------------------------------------------------------------
# Run loading, confinement, downloads
# ---------------------------------------------------------------------------
def test_load_run_root_confinement_and_downloads(tmp_path: Path):
    root_dir = tmp_path / "root"
    run_dir = root_dir / "20260101-000000-01_inertia"
    _write_fake_run(run_dir, n_frames=2)
    outside_dir = tmp_path / "outside" / "external-run"
    _write_fake_run(outside_dir, n_frames=1)

    app = create_app(runs_dir=tmp_path / "runs", root=str(root_dir))
    with TestClient(app) as client:
        loaded = client.post("/api/runs/load", json={"path": str(run_dir)})
        assert loaded.status_code == 200
        run_id = loaded.json()["run_id"]

        # loading by the run.json file path resolves to the same run
        again = client.post("/api/runs/load", json={"path": str(run_dir / "run.json")})
        assert again.status_code == 200
        assert again.json()["run_id"] == run_id

        data = client.get(f"/api/runs/{run_id}/data").json()
        assert data["run"]["scenario_id"] == "01_inertia"
        assert data["run"]["title"] == "Fake Run"
        assert len(data["observables"]) == 2
        assert data["n_frames"] == 2

        frame = client.get(f"/api/runs/{run_id}/frame/1")
        assert frame.status_code == 200
        assert "ATOM" in frame.text
        assert client.get(f"/api/runs/{run_id}/frame/2").status_code == 404

        download = client.get(f"/api/runs/{run_id}/download/run.log")
        assert download.status_code == 200
        assert "fake run log" in download.text
        assert client.get(f"/api/runs/{run_id}/download/trajectory.pdb").status_code == 200
        assert client.get(f"/api/runs/{run_id}/download/observables.json").status_code == 200
        assert client.get(f"/api/runs/{run_id}/download/secrets.txt").status_code in (400, 403, 404)

        page = client.get(f"/results/{run_id}")
        assert page.status_code == 200
        assert "Fake Run" in page.text

        # outside root -> 403 even when the path exists
        forbidden = client.post("/api/runs/load", json={"path": str(outside_dir)})
        assert forbidden.status_code == 403 and "detail" in forbidden.json()
        # outside root but nonexistent -> still 403 (confinement checked first)
        forbidden_missing = client.post("/api/runs/load", json={"path": str(tmp_path / "outside" / "missing")})
        assert forbidden_missing.status_code == 403

        # inside root but missing run.json -> 400
        empty = root_dir / "empty_dir"
        empty.mkdir()
        assert client.post("/api/runs/load", json={"path": str(empty)}).status_code == 400
        assert client.post("/api/runs/load", json={"path": str(root_dir / "missing")}).status_code == 400
        assert client.post("/api/runs/load", json={}).status_code == 400
        assert client.post("/api/runs/load", content="nope", headers={"content-type": "application/json"}).status_code == 400
        assert client.post("/api/runs/load", json={"path": str(run_dir / "run.log")}).status_code in (400, 403)

    # unrestricted loading on loopback when root is empty
    open_app = create_app(runs_dir=tmp_path / "runs_open", root="")
    with TestClient(open_app) as client:
        response = client.post("/api/runs/load", json={"path": str(outside_dir)})
        assert response.status_code == 200
        run_id = response.json()["run_id"]
        assert client.get(f"/api/runs/{run_id}/data").status_code == 200

    # unrestricted loading is loopback-only: a remote client needs --root
    with TestClient(open_app, client=("203.0.113.5", 12345)) as remote_client:
        response = remote_client.post("/api/runs/load", json={"path": str(outside_dir)})
        assert response.status_code == 403
    with TestClient(app, client=("203.0.113.5", 12345)) as remote_client:
        response = remote_client.post("/api/runs/load", json={"path": str(run_dir)})
        assert response.status_code == 200

    # runs already inside runs_dir resolve without /api/runs/load
    direct_dir = tmp_path / "runs_direct" / "20260202-000000-01_inertia"
    _write_fake_run(direct_dir, n_frames=1)
    direct_app = create_app(runs_dir=tmp_path / "runs_direct", root=str(tmp_path))
    with TestClient(direct_app) as client:
        assert client.get("/api/runs/20260202-000000-01_inertia/data").status_code == 200
        assert client.get("/api/runs/20260202-000000-01_inertia/frame/0").status_code == 200


# ---------------------------------------------------------------------------
# H2: symlink confinement inside --root
# ---------------------------------------------------------------------------
def test_root_symlink_confinement(tmp_path: Path):
    root_dir = tmp_path / "root_sym"
    root_dir.mkdir()
    outside = tmp_path / "outside_secret"
    _write_fake_run(
        outside,
        title="OUTSIDE SECRET",
        n_frames=1,
        observables=[{"step": 0, "time": 0.0, "secret": "OUTSIDE_OBS"}],
    )
    (outside / "run.log").write_text("TOP-SECRET-LOG-CONTENT\n", encoding="utf-8")

    evil = root_dir / "evil-run"
    evil.mkdir()
    for name in ("run.json", "observables.json", "trajectory.pdb", "run.log"):
        (evil / name).symlink_to(outside / name)

    app = create_app(runs_dir=tmp_path / "runs_sym", root=str(root_dir))
    with TestClient(app, raise_server_exceptions=False) as client:
        response = client.post("/api/runs/load", json={"path": str(evil)})
        assert response.status_code == 403
        assert "OUTSIDE" not in response.text
        assert str(outside) not in response.text

        link_dir = root_dir / "linked-run"
        link_dir.symlink_to(outside, target_is_directory=True)
        assert client.post("/api/runs/load", json={"path": str(link_dir)}).status_code == 403

        partial = root_dir / "partial-run"
        _write_fake_run(partial, n_frames=1)
        (partial / "run.log").unlink()
        (partial / "run.log").symlink_to(outside / "run.log")
        assert client.post("/api/runs/load", json={"path": str(partial)}).status_code == 403

        # Time-of-check/time-of-use: run passes load, then files become symlinks.
        clean = root_dir / "clean-run"
        _write_fake_run(clean, n_frames=1)
        loaded = client.post("/api/runs/load", json={"path": str(clean)})
        assert loaded.status_code == 200
        run_id = loaded.json()["run_id"]
        (clean / "observables.json").unlink()
        (clean / "observables.json").symlink_to(outside / "observables.json")
        assert client.get(f"/api/runs/{run_id}/data").status_code == 403
        (clean / "run.log").unlink()
        (clean / "run.log").symlink_to(outside / "run.log")
        assert client.get(f"/api/runs/{run_id}/download/run.log").status_code == 403
        (clean / "trajectory.pdb").unlink()
        (clean / "trajectory.pdb").symlink_to(outside / "trajectory.pdb")
        assert client.get(f"/api/runs/{run_id}/frame/0").status_code == 403
        (clean / "run.json").unlink()
        (clean / "run.json").symlink_to(outside / "run.json")
        assert client.get(f"/api/runs/{run_id}/download/run.json").status_code == 403
        assert client.get(f"/results/{run_id}").status_code == 403

    open_app = create_app(runs_dir=tmp_path / "runs_open_sym", root="")
    with TestClient(open_app, raise_server_exceptions=False) as client:
        assert client.post("/api/runs/load", json={"path": str(evil)}).status_code == 403


# ---------------------------------------------------------------------------
# H3: CSRF guards (Content-Type + Origin / Sec-Fetch-Site)
# ---------------------------------------------------------------------------
def test_csrf_content_type_origin_and_sec_fetch_site(client):
    payload = json.dumps({"scenario_id": "01_inertia", "steps": 2})
    response = client.post(
        "/api/sessions", content=payload, headers={"content-type": "text/plain"}
    )
    assert response.status_code == 415
    assert "detail" in response.json()

    response = client.post(
        "/api/sessions",
        content=payload,
        headers={"content-type": "text/plain", "origin": "http://evil.example"},
    )
    assert response.status_code == 403
    assert "access-control-allow-origin" not in response.headers

    response = client.post(
        "/api/sessions",
        json={"scenario_id": "01_inertia", "steps": 2},
        headers={"origin": "http://evil.example"},
    )
    assert response.status_code == 403

    for sec_fetch in ("cross-site", "same-site"):
        response = client.post(
            "/api/sessions",
            json={"scenario_id": "01_inertia", "steps": 2},
            headers={"sec-fetch-site": sec_fetch},
        )
        assert response.status_code == 403, sec_fetch

    assert (
        client.post(
            "/api/sessions",
            json={"scenario_id": "01_inertia", "steps": 2},
            headers={"origin": "null"},
        ).status_code
        == 403
    )
    assert (
        client.post(
            "/api/sessions",
            json={"scenario_id": "01_inertia", "steps": 2},
            headers={"origin": "https://testserver"},
        ).status_code
        == 403
    )

    response = client.post(
        "/api/sessions",
        json={"scenario_id": "01_inertia", "steps": 2},
        headers={"origin": "http://testserver", "sec-fetch-site": "same-origin"},
    )
    assert response.status_code == 200
    session_id = response.json()["session_id"]

    assert (
        client.post(
            f"/api/sessions/{session_id}/control",
            json={"action": "step"},
            headers={"origin": "http://evil.example"},
        ).status_code
        == 403
    )
    assert (
        client.post(
            f"/api/sessions/{session_id}/control",
            content=json.dumps({"action": "step"}),
            headers={"content-type": "text/plain", "origin": "http://testserver"},
        ).status_code
        == 415
    )
    assert (
        client.post(
            f"/api/sessions/{session_id}/control",
            json={"action": "step"},
            headers={"origin": "http://testserver"},
        ).status_code
        == 200
    )
    assert (
        client.post(
            "/api/runs/load",
            json={"path": "whatever"},
            headers={"origin": "http://evil.example"},
        ).status_code
        == 403
    )
    assert (
        client.post(
            "/api/runs/load",
            content='{"path": "whatever"}',
            headers={"content-type": "text/plain"},
        ).status_code
        == 415
    )
    # Unsafe-method CSRF protection does not break read-only GET requests.
    assert (
        client.get(
            "/api/health",
            headers={"origin": "http://evil.example", "sec-fetch-site": "cross-site"},
        ).status_code
        == 200
    )


def test_request_limits_steps_dt_seed_and_scenario_data(client):
    bodies = [
        {"scenario_id": "01_inertia", "steps": MAX_STEPS + 1},
        {"scenario_id": "01_inertia", "steps": 1_000_000_000},
        {"scenario_id": "03_bond", "dt": MAX_DT + 0.001},
        {"scenario_id": "03_bond", "dt": 1000.0},
        {"scenario_id": "03_bond", "dt": 1e300},
        {"scenario_id": "03_bond", "seed": -1},
        {"scenario_id": "03_bond", "seed": MAX_SEED + 1},
        {"scenario_id": "03_bond", "seed": 10**30},
        {"scenario_id": "03_bond", "parameters": {"bond_k": float("nan")}},
        {"scenario_id": "03_bond", "parameters": {"bond_k": float("inf")}},
        {"scenario_id": "03_bond", "parameters": {"bond_k": True}},
    ]
    for body in bodies:
        params = body.get("parameters")
        has_nonfinite = isinstance(params, dict) and any(
            isinstance(value, float) and not math.isfinite(value) for value in params.values()
        )
        if has_nonfinite:
            response = client.post(
                "/api/sessions",
                content=json.dumps(body),
                headers={"content-type": "application/json"},
            )
        else:
            response = client.post("/api/sessions", json=body)
        assert response.status_code == 400, (body, response.status_code, response.text)
        assert "detail" in response.json()

    # The largest allowed timeline (within step and frame caps) is accepted.
    scenario = _scenario_public("01_inertia")
    stride = int(scenario["run"]["frame_stride"])
    allowed_steps = min(MAX_STEPS, (MAX_FRAMES - 1) * stride)
    expected_frames = 1 + math.ceil(allowed_steps / stride)
    assert expected_frames <= MAX_FRAMES
    response = client.post(
        "/api/sessions",
        json={"scenario_id": "01_inertia", "steps": allowed_steps, "demo_fps": 0},
    )
    assert response.status_code == 200
    assert response.json()["total_steps"] == allowed_steps
    assert response.json()["total_frames"] == expected_frames
    assert client.post(f"/api/sessions/{response.json()['session_id']}/close").status_code == 200
    # One more step beyond the frame cap is rejected when still within MAX_STEPS.
    if allowed_steps + 1 <= MAX_STEPS:
        too_many = client.post(
            "/api/sessions",
            json={"scenario_id": "01_inertia", "steps": allowed_steps + 1},
        )
        assert too_many.status_code == 400
        assert "frames" in too_many.json()["detail"]
    # Scenario-safe data caps guard pathological stride/step combinations.
    with pytest.raises(ValueError):
        validate_run_size((MAX_FRAMES - 1) * stride + 1, stride, stride)
    with pytest.raises(ValueError):
        validate_run_size(MAX_STEPS + 1, stride, stride)
    assert MAX_SAMPLES > 0 and MAX_FRAMES > 0


# ---------------------------------------------------------------------------
# M1: non-finite detection in worker / session / CLI
# ---------------------------------------------------------------------------
def test_nonfinite_simulation_fails_cleanly(client, runs_dir: Path):
    response = client.post(
        "/api/sessions",
        json={
            "scenario_id": "03_bond",
            "steps": 60,
            "dt": 1.0,
            "seed": 1,
            "demo_fps": 0,
            "parameters": {"bond_k": 600000.0, "bond_r0": 0.08},
        },
    )
    assert response.status_code == 200
    session_id = response.json()["session_id"]
    assert client.post(f"/api/sessions/{session_id}/control", json={"action": "start"}).status_code == 200
    state = _wait_until(
        lambda: (lambda s: s if s["status"] in ("finished", "error") else None)(
            client.get(f"/api/sessions/{session_id}/state").json()
        )
    )
    assert state["status"] == "error"
    assert state["error"] and "finite" in state["error"].lower()
    assert state["run_id"] is None and state["summary"] is None
    raw = client.get(f"/api/sessions/{session_id}/state")
    assert "NaN" not in raw.text and "Infinity" not in raw.text
    _strict_json_loads(raw.text)
    assert not runs_dir.exists() or not list(runs_dir.glob("*/run.json"))


def test_worker_rejects_injected_nonfinite_sample_and_event(client, app, runs_dir: Path):
    session_id = client.post(
        "/api/sessions", json={"scenario_id": "03_bond", "steps": 20, "seed": 1, "demo_fps": 0}
    ).json()["session_id"]
    worker = app.state.manager.get(session_id).worker
    runner = worker._runner
    real_step = runner.step_once

    def poisoned_sample():
        outcome = real_step()
        runner.samples.append(
            {
                "step": runner.step,
                "time": 0.0,
                "energy": {"potential": float("nan"), "kinetic": 0.0, "total": float("nan"), "terms": {}},
                "temperature": None,
                "virial": 0.0,
                "pressure": None,
                "structure": {},
            }
        )
        return outcome

    runner.step_once = poisoned_sample
    assert client.post(f"/api/sessions/{session_id}/control", json={"action": "start"}).status_code == 200
    state = _wait_until(
        lambda: (lambda s: s if s["status"] in ("finished", "error") else None)(
            client.get(f"/api/sessions/{session_id}/state").json()
        )
    )
    assert state["status"] == "error"
    assert state["error"] and "non-finite" in state["error"].lower()
    assert state["run_id"] is None
    raw = client.get(f"/api/sessions/{session_id}/state")
    assert "NaN" not in raw.text and "Infinity" not in raw.text
    _strict_json_loads(raw.text)

    session2 = client.post(
        "/api/sessions", json={"scenario_id": "03_bond", "steps": 20, "seed": 1, "demo_fps": 0}
    ).json()["session_id"]
    worker2 = app.state.manager.get(session2).worker
    runner2 = worker2._runner
    real_step2 = runner2.step_once

    def poisoned_event():
        outcome = real_step2()
        outcome.events.append(
            {
                "event": "stage",
                "stage": "force_eval",
                "step": runner2.step,
                "term_energies": {"bond": float("inf")},
                "virial": float("nan"),
            }
        )
        return outcome

    runner2.step_once = poisoned_event
    assert client.post(f"/api/sessions/{session2}/control", json={"action": "start"}).status_code == 200
    state2 = _wait_until(
        lambda: (lambda s: s if s["status"] in ("finished", "error") else None)(
            client.get(f"/api/sessions/{session2}/state").json()
        )
    )
    assert state2["status"] == "error"
    assert state2["error"] and "non-finite" in state2["error"].lower()
    assert "NaN" not in client.get(f"/api/sessions/{session2}/state").text
    assert not runs_dir.exists() or not list(runs_dir.glob("*/run.json"))


# ---------------------------------------------------------------------------
# H4: session cap, pruning, close endpoints, TTL cleanup
# ---------------------------------------------------------------------------
def test_session_prune_enforces_max_and_evicts_terminal_first(tmp_path: Path):
    app1 = create_app(
        runs_dir=tmp_path / "runs_prune1", root=str(tmp_path), allowed_hosts=["testserver"]
    )
    with TestClient(app1) as client:
        ids = []
        for _ in range(MAX_SESSIONS + 6):
            response = client.post(
                "/api/sessions",
                json={"scenario_id": "01_inertia", "steps": 1, "demo_fps": 0},
            )
            assert response.status_code == 200
            ids.append(response.json()["session_id"])
        manager = app1.state.manager
        assert manager.max_sessions == MAX_SESSIONS
        assert len(manager._sessions) == MAX_SESSIONS
        assert not manager.has_session(ids[0])
        assert manager.has_session(ids[-1])
        assert client.get(f"/api/sessions/{ids[-1]}/state").status_code == 200

    app2 = create_app(
        runs_dir=tmp_path / "runs_prune2", root=str(tmp_path), allowed_hosts=["testserver"]
    )
    manager2 = app2.state.manager
    manager2.max_sessions = 2
    with TestClient(app2) as client:
        s1 = client.post("/api/sessions", json={"scenario_id": "01_inertia", "steps": 1, "demo_fps": 0}).json()["session_id"]
        s2 = client.post("/api/sessions", json={"scenario_id": "01_inertia", "steps": 1, "demo_fps": 0}).json()["session_id"]
        assert client.post(f"/api/sessions/{s2}/control", json={"action": "start"}).status_code == 200
        _wait_until(lambda: client.get(f"/api/sessions/{s2}/state").json()["status"] == "finished")
        s3 = client.post("/api/sessions", json={"scenario_id": "01_inertia", "steps": 1, "demo_fps": 0}).json()["session_id"]
        assert len(manager2._sessions) == 2
        assert not manager2.has_session(s2)
        assert manager2.has_session(s1) and manager2.has_session(s3)


def test_session_close_and_delete_endpoints(client, app):
    scenario = _scenario_public("01_inertia")
    stride = int(scenario["run"]["frame_stride"])
    session_id = client.post(
        "/api/sessions",
        json={"scenario_id": "01_inertia", "steps": stride * 10, "seed": 1, "demo_fps": 1},
    ).json()["session_id"]
    worker = app.state.manager.get(session_id).worker
    assert client.post(f"/api/sessions/{session_id}/control", json={"action": "start"}).status_code == 200
    response = client.post(f"/api/sessions/{session_id}/close")
    assert response.status_code == 200 and response.json() == {"ok": True}
    assert client.post(f"/api/sessions/{session_id}/close").status_code == 200
    assert not app.state.manager.has_session(session_id)
    missing_state = client.get(f"/api/sessions/{session_id}/state")
    assert missing_state.status_code == 404
    assert "session not found" in missing_state.json().get("detail", "").lower()
    assert client.post(f"/api/sessions/{session_id}/control", json={"action": "start"}).status_code == 404
    assert client.get(f"/api/sessions/{session_id}/frame/0").status_code == 404
    _wait_until(lambda: worker._thread is None or not worker._thread.is_alive(), timeout=3.0)
    assert worker.status == "cancelled"

    session2 = client.post(
        "/api/sessions", json={"scenario_id": "01_inertia", "steps": 1, "demo_fps": 0}
    ).json()["session_id"]
    assert (
        client.post(
            f"/api/sessions/{session2}/close",
            headers={"origin": "http://evil.example"},
        ).status_code
        == 403
    )
    assert app.state.manager.has_session(session2)
    response = client.delete(f"/api/sessions/{session2}")
    assert response.status_code == 200 and response.json() == {"ok": True}
    assert not app.state.manager.has_session(session2)
    assert client.delete(f"/api/sessions/{session2}").status_code == 200

    session3 = client.post(
        "/api/sessions", json={"scenario_id": "01_inertia", "steps": 1, "demo_fps": 0}
    ).json()["session_id"]
    response = client.delete(f"/api/sessions/{session3}/close")
    assert response.status_code == 200 and response.json() == {"ok": True}
    assert not app.state.manager.has_session(session3)


def test_session_ttl_and_idle_cleanup(client, app):
    manager = app.state.manager
    old_ttl, old_idle = manager.session_ttl, manager.idle_ttl
    try:
        manager.session_ttl = 30.0
        manager.idle_ttl = 0.05
        session_id = client.post(
            "/api/sessions", json={"scenario_id": "01_inertia", "steps": 1, "demo_fps": 0}
        ).json()["session_id"]
        time.sleep(0.12)
        assert manager.cleanup_expired() == 1
        assert not manager.has_session(session_id)
        assert client.get(f"/api/sessions/{session_id}/state").status_code == 404

        session2 = client.post(
            "/api/sessions", json={"scenario_id": "01_inertia", "steps": 1}
        ).json()["session_id"]
        time.sleep(0.12)
        assert client.get(f"/api/sessions/{session2}/state").status_code == 404
        assert not manager.has_session(session2)

        manager.idle_ttl = 30.0
        manager.session_ttl = 0.05
        session3 = client.post(
            "/api/sessions", json={"scenario_id": "01_inertia", "steps": 1}
        ).json()["session_id"]
        time.sleep(0.12)
        assert manager.cleanup_expired() == 1
        assert not manager.has_session(session3)
    finally:
        manager.session_ttl = old_ttl
        manager.idle_ttl = old_idle


# ---------------------------------------------------------------------------
# M2: load_run strict path handling, canonical ids, no absolute-path leaks
# ---------------------------------------------------------------------------
def test_load_saved_run_keeps_id_and_strict_path_handling(tmp_path: Path):
    runs = tmp_path / "runs_saved"
    existing = runs / "20260101-000000-01_inertia"
    _write_fake_run(existing)
    outside_same = tmp_path / "outside" / "20260101-000000-01_inertia"
    _write_fake_run(outside_same, title="External Same Name")

    app = create_app(runs_dir=runs, root=str(tmp_path))
    with TestClient(app) as client:
        response = client.post("/api/runs/load", json={"path": str(existing)})
        assert response.status_code == 200
        assert response.json()["run_id"] == "20260101-000000-01_inertia"
        recent_ids = [item["run_id"] for item in app.state.manager.list_recent_runs()]
        assert recent_ids == ["20260101-000000-01_inertia"]

        response = client.post("/api/runs/load", json={"path": "  " + str(existing) + "  "})
        assert response.status_code == 200
        assert response.json()["run_id"] == "20260101-000000-01_inertia"

        response = client.post("/api/runs/load", json={"path": str(outside_same)})
        assert response.status_code == 200
        alias = response.json()["run_id"]
        assert alias != "20260101-000000-01_inertia"
        assert alias.startswith("20260101-000000-01_inertia-")

        assert (
            client.post("/api/runs/load", json={"path": str(existing / "does-not-exist")}).status_code
            == 400
        )
        assert (
            client.post("/api/runs/load", json={"path": str(existing / "run.log")}).status_code
            == 400
        )
        assert (
            client.post(
                "/api/runs/load", json={"path": str(tmp_path / "missing_inside_root")}
            ).status_code
            == 400
        )
        outside_missing = client.post(
            "/api/runs/load", json={"path": str(tmp_path.parent / "die_outside_missing_dir")}
        )
        assert outside_missing.status_code == 403

        for payload in (
            {"path": str(tmp_path / "missing_inside_root")},
            {"path": str(existing / "nope")},
            {"path": "relative_missing_dir"},
        ):
            result = client.post("/api/runs/load", json=payload)
            assert result.status_code in (400, 403)
            detail = result.json().get("detail", "")
            assert str(tmp_path) not in detail
            assert str(Path.cwd()) not in detail
            assert "/" not in detail


# ---------------------------------------------------------------------------
# M3: malformed run metadata never crashes templates or emits NaN JSON
# ---------------------------------------------------------------------------
def test_malformed_run_metadata_sanitized(tmp_path: Path):
    runs = tmp_path / "runs_malformed"
    _write_fake_run(runs / "bad-summary", extra_run={"summary": {"energy_initial": "not-a-number", "checks": []}})
    _write_fake_run(runs / "bad-checks", extra_run={"checks": {"oops": 1}, "summary": {"checks": {}}})
    _write_fake_run(runs / "xss-title", title='<img src=x onerror="alert(1)">')
    _write_fake_run(runs / "bad-summary-list", extra_run={"summary": []})
    _write_fake_run(
        runs / "bad-fields",
        extra_run={"created_at": 123, "checks": [{"passed": True, "label": {"x": 1}}]},
    )
    _write_fake_run(
        runs / "nan-summary",
        extra_run={"summary": {"energy_initial": float("nan")}},
        observables=[{"step": 0, "time": 0.0, "v": float("nan")}],
    )
    app = create_app(runs_dir=runs, root=str(tmp_path))
    with TestClient(app, raise_server_exceptions=False) as client:
        for run_id in ("bad-summary", "bad-checks", "bad-summary-list", "bad-fields", "nan-summary"):
            page = client.get(f"/results/{run_id}")
            assert page.status_code == 200, (run_id, page.status_code, page.text[:200])
            assert "服务器开小差" not in page.text
            data = client.get(f"/api/runs/{run_id}/data")
            assert data.status_code == 200, (run_id, data.status_code, data.text[:200])
            assert "NaN" not in data.text and "Infinity" not in data.text
            _strict_json_loads(data.text)

        page = client.get("/results/xss-title")
        assert page.status_code == 200
        assert "<img src=x" not in page.text
        assert "&lt;img" in page.text
        index = client.get("/")
        assert index.status_code == 200
        assert "<img src=x" not in index.text
        assert "&lt;img" in index.text

        loaded = client.post("/api/runs/load", json={"path": str(runs / "bad-summary")})
        assert loaded.status_code == 200
        recent = app.state.manager.list_recent_runs()
        assert all(isinstance(item.get("title"), str) for item in recent)


# ---------------------------------------------------------------------------
# M4: reset epoch and cursor semantics
# ---------------------------------------------------------------------------
def test_state_epoch_and_stale_cursor_replay(client):
    scenario = _scenario_public("03_bond")
    stride = int(scenario["run"]["frame_stride"])
    steps = stride * 4
    expected_frames = 1 + math.ceil(steps / stride)
    session_id = client.post(
        "/api/sessions",
        json={"scenario_id": "03_bond", "steps": steps, "seed": 2, "demo_fps": 0},
    ).json()["session_id"]
    initial = client.get(f"/api/sessions/{session_id}/state").json()
    assert initial["epoch"] == 0
    assert {
        "session_id",
        "epoch",
        "status",
        "step",
        "total_steps",
        "samples",
        "frame_index",
        "frame_count",
        "frame_stride",
        "total_frames",
        "demo_fps",
        "logs",
        "stage_trace",
        "summary",
        "run_id",
        "error",
    } <= set(initial)

    assert client.post(f"/api/sessions/{session_id}/control", json={"action": "start"}).status_code == 200
    final_state = _wait_until(
        lambda: (lambda s: s if s["status"] in ("finished", "error") else None)(
            client.get(f"/api/sessions/{session_id}/state").json()
        )
    )
    assert final_state["status"] == "finished"
    assert final_state["epoch"] == 0
    n_samples = len(final_state["samples"])
    n_logs = len(final_state["logs"])
    assert final_state["frame_count"] == expected_frames
    assert final_state["total_frames"] == expected_frames
    assert n_samples == expected_frames and n_logs >= 2
    assert client.get(
        f"/api/sessions/{session_id}/state",
        params={"since_sample": n_samples, "since_log": n_logs},
    ).json()["samples"] == []

    assert client.post(f"/api/sessions/{session_id}/control", json={"action": "reset"}).status_code == 200
    reset_state = client.get(f"/api/sessions/{session_id}/state").json()
    assert reset_state["epoch"] == 1
    assert reset_state["status"] == "ready" and reset_state["step"] == 0
    assert len(reset_state["samples"]) == 1 and reset_state["logs"] == []

    # Stale cursors larger than the current list replay the current data.
    stale = client.get(
        f"/api/sessions/{session_id}/state",
        params={"since_sample": n_samples, "since_log": n_logs},
    ).json()
    assert stale["epoch"] == 1
    assert len(stale["samples"]) == 1 and stale["samples"][0]["step"] == 0
    assert stale["logs"] == []

    assert client.post(f"/api/sessions/{session_id}/control", json={"action": "step"}).status_code == 200
    stale_after_step = client.get(
        f"/api/sessions/{session_id}/state",
        params={"since_sample": n_samples, "since_log": n_logs},
    ).json()
    assert len(stale_after_step["samples"]) == 2
    assert stale_after_step["frame_index"] == 1 and stale_after_step["frame_count"] == 2
    assert len(stale_after_step["logs"]) == 1
    assert stale_after_step["logs"][0]["seq"] == 0

    assert client.post(f"/api/sessions/{session_id}/control", json={"action": "reset"}).status_code == 200
    assert client.get(f"/api/sessions/{session_id}/state").json()["epoch"] == 2


# ---------------------------------------------------------------------------
# M9: blocking POST routes run in the threadpool (event loop stays responsive)
# ---------------------------------------------------------------------------
def test_blocking_post_routes_do_not_block_event_loop(app, client, tmp_path: Path):
    manager = app.state.manager

    async def measure(method: str, path: str, body: dict, manager_attr: str):
        original = getattr(manager, manager_attr)

        def slow(*args, **kwargs):
            time.sleep(0.3)
            return original(*args, **kwargs)

        setattr(manager, manager_attr, slow)
        try:
            transport = httpx.ASGITransport(app=app)
            async with httpx.AsyncClient(transport=transport, base_url="http://testserver") as ac:
                task = asyncio.create_task(ac.request(method, path, json=body))
                await asyncio.sleep(0.05)
                start = time.perf_counter()
                health = await ac.get("/api/health")
                elapsed = time.perf_counter() - start
                response = await task
            return health, elapsed, response
        finally:
            if manager.__dict__.get(manager_attr) is slow:
                manager.__dict__.pop(manager_attr, None)

    health, elapsed, response = asyncio.run(
        measure("POST", "/api/sessions", {"scenario_id": "01_inertia", "steps": 2}, "create")
    )
    assert health.status_code == 200 and response.status_code == 200
    assert elapsed < 0.15, elapsed
    session_id = response.json()["session_id"]

    health, elapsed, response = asyncio.run(
        measure(
            "POST",
            f"/api/sessions/{session_id}/control",
            {"action": "step"},
            "control",
        )
    )
    assert health.status_code == 200 and response.status_code == 200
    assert elapsed < 0.15, elapsed

    run_dir = tmp_path / "eventloop-run"
    _write_fake_run(run_dir)
    health, elapsed, response = asyncio.run(
        measure("POST", "/api/runs/load", {"path": str(run_dir)}, "load_run")
    )
    assert health.status_code == 200 and response.status_code == 200
    assert elapsed < 0.15, elapsed


# ---------------------------------------------------------------------------
# L1: strict Host header parsing
# ---------------------------------------------------------------------------
def test_host_header_strict_parsing_and_guard(tmp_path: Path):
    from duivyengine.web.backend.server import _host_name

    assert _host_name("[::1]:9000") == "::1"
    assert _host_name("LOCALHOST:9000") == "localhost"
    assert _host_name("localhost.:9000") == "localhost"
    assert _host_name("127.0.0.1.:9000") == "127.0.0.1"
    assert _host_name("127.0.0.1") == "127.0.0.1"
    assert _host_name("[::1]") == "::1"
    for bad in (
        "[::1].evil.example",
        "[::1]evil.example:1234",
        "[::1]:notaport",
        "127.0.0.1:9000:9000",
        "127.0.0.1:9000@evil.example",
        "[not-ipv6]:80",
        "",
        ".",
        "localhost..:9000",
        "evil example",
    ):
        assert _host_name(bad) == "", bad

    app = create_app(
        runs_dir=tmp_path / "runs_host",
        root="",
        allowed_hosts=["::1", "localhost", "127.0.0.1"],
    )
    with TestClient(app) as client:
        cases = {
            "[::1]:9000": 200,
            "[::1].evil.example": 403,
            "[::1]evil.example:1234": 403,
            "[::1]:notaport": 403,
            "localhost.:9000": 200,
            "LOCALHOST:9000": 200,
            "127.0.0.1.:9000": 200,
            "127.0.0.1:9000:9000": 403,
            "evil.example": 403,
            "127.0.0.1:9000@evil.example": 403,
        }
        for host, expected in cases.items():
            response = client.get("/api/health", headers={"host": host})
            assert response.status_code == expected, (host, response.status_code)


# ---------------------------------------------------------------------------
# L4: CLI run failures must not leave empty output directories / NaN JSON
# ---------------------------------------------------------------------------
def test_cli_run_failures_leave_no_output_directory(tmp_path: Path, monkeypatch, capsys):
    from duivyengine.engine import scenario as scenario_mod

    cases = [
        (["run", "03_bond", "--set", "bond_k=999999999999"], "range"),
        (["run", "03_bond", "--set", "bond_k=abc"], "type"),
        (["run", "03_bond", "--set", "bond_k=nan"], "nan"),
        (["run", "03_bond", "--set", "bond_k=inf"], "inf"),
        (["run", "03_bond", "--set", "bond_k=true"], "bool"),
        (["run", "03_bond", "--set", "badvalue"], "noequals"),
        (["run", "01_inertia", "--steps", "0"], "steps0"),
        (["run", "01_inertia", "--steps", str(MAX_STEPS + 1)], "stepscap"),
        (["run", "03_bond", "--dt", str(MAX_DT + 1)], "dtcap"),
        (["run", "03_bond", "--dt", "1000", "--steps", "30", "--quiet"], "dt1000"),
        (["run", "01_inertia", "--seed", "-1"], "seedneg"),
        (["run", "01_inertia", "--seed", str(MAX_SEED + 1)], "seedcap"),
        (["run", "no_such_scenario"], "unknown"),
    ]
    for args, label in cases:
        out_dir = tmp_path / f"bad_out_{label}"
        with pytest.raises(SystemExit) as exc:
            main(args + ["-o", str(out_dir)])
        assert exc.value.code not in (0, None), label
        assert not out_dir.exists(), label

    existing_file = tmp_path / "afile"
    existing_file.write_text("x", encoding="utf-8")
    with pytest.raises(SystemExit):
        main(["run", "01_inertia", "-o", str(existing_file), "--steps", "1"])
    assert existing_file.is_file() and existing_file.read_text(encoding="utf-8") == "x"

    # Real engine overflow (within the dt cap) is reported and leaves no output.
    out_overflow = tmp_path / "out_overflow"
    with pytest.raises(SystemExit) as exc:
        main(
            [
                "run",
                "03_bond",
                "-o",
                str(out_overflow),
                "--dt",
                "1.0",
                "--steps",
                "60",
                "--quiet",
                "--set",
                "bond_k=600000",
                "--set",
                "bond_r0=0.08",
            ]
        )
    assert exc.value.code not in (0, None)
    assert not out_overflow.exists()

    # Injected non-finite runner result is rejected before writing anything.
    real_runner = scenario_mod.ScenarioRunner

    class PoisonRunner(real_runner):
        def step_once(self):
            outcome = super().step_once()
            outcome.events.append(
                {
                    "event": "stage",
                    "stage": "force_eval",
                    "step": self.step,
                    "term_energies": {"bond": float("nan")},
                    "virial": 0.0,
                }
            )
            return outcome

    monkeypatch.setattr(scenario_mod, "ScenarioRunner", PoisonRunner)
    out_poison = tmp_path / "out_poison"
    with pytest.raises(SystemExit) as exc:
        main(["run", "03_bond", "-o", str(out_poison), "--steps", "5", "--quiet"])
    assert exc.value.code not in (0, None)
    assert "non-finite" in str(exc.value)
    assert not out_poison.exists()

    # Default output directory is also not created for failed runs.
    monkeypatch.chdir(tmp_path)
    with pytest.raises(SystemExit):
        main(["run", "03_bond", "--dt", "1000", "--quiet"])
    assert not (tmp_path / "die_runs").exists()


# ---------------------------------------------------------------------------
# L5: die web host validation, app-before-banner, browser readiness
# ---------------------------------------------------------------------------
def test_cli_web_rejects_invalid_host_and_builds_before_banner(tmp_path: Path, monkeypatch, capsys):
    import uvicorn

    import duivyengine.__main__ as cli

    calls: dict = {}
    monkeypatch.setattr(uvicorn, "run", lambda application, **kwargs: calls.update(kwargs))
    monkeypatch.setattr(cli, "_schedule_browser_open", lambda *args, **kwargs: None)

    with pytest.raises(SystemExit) as exc:
        main(
            [
                "web",
                "--host",
                "999.999.1.1",
                "--port",
                "8899",
                "--no-browser",
                "--runs-dir",
                str(tmp_path / "runs"),
            ]
        )
    assert "resolve bind host" in str(exc.value)
    assert "no free port" not in str(exc.value)
    assert capsys.readouterr().out == ""
    assert calls == {}

    with pytest.raises(SystemExit) as exc:
        main(
            [
                "web",
                "--host",
                "",
                "--port",
                "8898",
                "--no-browser",
                "--runs-dir",
                str(tmp_path / "runs"),
            ]
        )
    assert "--host" in str(exc.value)
    assert capsys.readouterr().out == ""
    assert calls == {}

    with socket.socket() as probe:
        probe.bind(("127.0.0.1", 0))
        free_port = probe.getsockname()[1]
    with pytest.raises(SystemExit) as exc:
        main(
            [
                "web",
                "--host",
                "127.0.0.1",
                "--port",
                str(free_port),
                "--no-browser",
                "--content",
                str(tmp_path / "missing_content"),
                "--runs-dir",
                str(tmp_path / "runs"),
            ]
        )
    assert "content" in str(exc.value).lower()
    assert str(tmp_path) not in str(exc.value)
    assert capsys.readouterr().out == ""
    assert calls == {}

    assert cli._is_loopback_host("localhost.") is True
    assert cli._is_loopback_host("::ffff:127.0.0.1") is True
    assert cli._access_urls("", 8888) == []
    with pytest.raises(SystemExit) as exc:
        cli._free_port("999.999.1.1", 8899)
    assert "resolve bind host" in str(exc.value)


def test_cli_web_browser_readiness_helpers(monkeypatch):
    import duivyengine.__main__ as cli

    server = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    try:
        server.bind(("127.0.0.1", 0))
        server.listen(1)
        port = server.getsockname()[1]
        assert cli._wait_for_server_ready("127.0.0.1", port, timeout=1.0, interval=0.01) is True
        opened: list[str] = []
        monkeypatch.setattr(cli, "_open_browser", lambda url: opened.append(url))
        thread = cli._schedule_browser_open(
            f"http://127.0.0.1:{port}/", "127.0.0.1", port, timeout=1.0
        )
        thread.join(2.0)
        assert opened == [f"http://127.0.0.1:{port}/"]
    finally:
        server.close()

    with socket.socket() as probe:
        probe.bind(("127.0.0.1", 0))
        closed_port = probe.getsockname()[1]
    assert cli._wait_for_server_ready("127.0.0.1", closed_port, timeout=0.08, interval=0.01) is False
    opened.clear()
    thread = cli._schedule_browser_open(
        f"http://127.0.0.1:{closed_port}/", "127.0.0.1", closed_port, timeout=0.08
    )
    thread.join(1.0)
    assert opened == []


# ---------------------------------------------------------------------------
# L6: allowed_hosts enumerates all local interface addresses
# ---------------------------------------------------------------------------
def test_allowed_hosts_enumerates_local_interfaces(monkeypatch):
    import duivyengine.__main__ as cli

    real_getaddrinfo = socket.getaddrinfo
    hostname = socket.gethostname()

    def fake_getaddrinfo(host, port, family=0, type=0, proto=0, flags=0):
        if host == hostname:
            if family == socket.AF_INET6:
                return []
            return [
                (socket.AF_INET, socket.SOCK_STREAM, 6, "", ("10.55.66.77", port or 0)),
                (socket.AF_INET, socket.SOCK_STREAM, 6, "", ("10.55.66.88", port or 0)),
            ]
        return real_getaddrinfo(host, port, family, type, proto, flags)

    monkeypatch.setattr(cli.socket, "getaddrinfo", fake_getaddrinfo)
    monkeypatch.setattr(cli, "_probe_ipv4", lambda: "10.88.99.11")
    ips = cli._local_ipv4s()
    assert "10.55.66.77" in ips and "10.55.66.88" in ips and "10.88.99.11" in ips
    hosts = cli._allowed_hosts("0.0.0.0")
    for expected in ("10.55.66.77", "10.55.66.88", "10.88.99.11", "127.0.0.1", "localhost"):
        assert expected in hosts
    assert "0.0.0.0" not in hosts


def test_allowed_hosts_offline_still_has_loopback(monkeypatch):
    import duivyengine.__main__ as cli

    def fail(*args, **kwargs):
        raise socket.gaierror("offline")

    monkeypatch.setattr(cli.socket, "getaddrinfo", fail)
    monkeypatch.setattr(cli.socket, "gethostbyname_ex", fail)
    monkeypatch.setattr(cli, "_probe_ipv4", lambda: "")
    hosts = cli._allowed_hosts("0.0.0.0")
    assert "127.0.0.1" in hosts and "localhost" in hosts and "::1" in hosts


# ---------------------------------------------------------------------------
# Round-2 fixes: N3 invalid path resolution, N4 long ids, N5 error paths,
# N6 JSON recursion/body limits, N12 banner flush, N13 host normalization
# ---------------------------------------------------------------------------
def test_load_run_invalid_paths_return_400(tmp_path: Path):
    root = tmp_path / "root"
    root.mkdir()
    loop_dir = root / "loopdir"
    loop_dir.symlink_to(loop_dir)
    app = create_app(runs_dir=tmp_path / "runs", root=str(root))
    with TestClient(app, raise_server_exceptions=False) as client:
        bad_paths = [
            "abc\x00def",
            "~die_no_such_user_9f3a/dir",
            str(loop_dir),
            str(loop_dir / "child"),
        ]
        for bad in bad_paths:
            response = client.post("/api/runs/load", json={"path": bad})
            assert response.status_code == 400, (bad, response.status_code, response.text)
            detail = response.json().get("detail", "")
            assert "invalid path" in detail
            assert str(tmp_path) not in detail
            assert str(root) not in detail


def test_long_external_run_id_is_bounded(tmp_path: Path):
    root = tmp_path / "root_long"
    root.mkdir()
    long_name = "20260101-000000-" + "x" * 140
    long_dir = root / "external" / long_name
    _write_fake_run(long_dir, title="Long External", n_frames=1)
    app = create_app(runs_dir=tmp_path / "runs_long", root=str(root))
    with TestClient(app) as client:
        loaded = client.post("/api/runs/load", json={"path": str(long_dir)})
        assert loaded.status_code == 200
        run_id = loaded.json()["run_id"]
        assert len(run_id) <= 80
        page = client.get(f"/results/{run_id}")
        assert page.status_code == 200
        assert f'data-run-id="{run_id}"' in page.text
        assert f"/api/runs/{run_id}/download/run.json" in page.text
        data = client.get(f"/api/runs/{run_id}/data")
        assert data.status_code == 200
        assert data.json()["run"]["run_id"] == run_id
        assert client.get(f"/api/runs/{run_id}/frame/0").status_code == 200
        recent = app.state.manager.list_recent_runs()
        assert any(item["run_id"] == run_id for item in recent)


def test_worker_save_failure_sanitizes_paths(tmp_path: Path):
    runs_file = tmp_path / "runs_is_file"
    runs_file.write_text("not a directory", encoding="utf-8")
    app = create_app(runs_dir=runs_file, root=str(tmp_path))
    with TestClient(app) as client:
        session_id = client.post(
            "/api/sessions", json={"scenario_id": "01_inertia", "steps": 1, "demo_fps": 0}
        ).json()["session_id"]
        assert client.post(f"/api/sessions/{session_id}/control", json={"action": "start"}).status_code == 200
        state = _wait_until(
            lambda: (lambda s: s if s["status"] in ("finished", "error") else None)(
                client.get(f"/api/sessions/{session_id}/state").json()
            )
        )
        assert state["status"] == "error"
        assert state["error"] and "failed to save run" in state["error"]
        assert str(runs_file) not in state["error"]
        assert state["run_id"] is None
        raw = client.get(f"/api/sessions/{session_id}/state")
        assert str(runs_file) not in raw.text
        assert "runs_is_file" not in raw.text
        _strict_json_loads(raw.text)
        assert all(str(runs_file) not in entry.get("message", "") for entry in state["logs"])

    # A write_run_dir exception that embeds an absolute path is sanitized too.
    runs_dir = tmp_path / "runs_write_error"
    app2 = create_app(runs_dir=runs_dir, root=str(tmp_path))
    with TestClient(app2) as client:
        session_id = client.post(
            "/api/sessions", json={"scenario_id": "01_inertia", "steps": 1, "demo_fps": 0}
        ).json()["session_id"]
        worker = app2.state.manager.get(session_id).worker

        def failing_write(*args, **kwargs):
            raise OSError(f"[Errno 13] Permission denied: '{runs_dir}/{worker._run_id or 'run'}'")

        worker._runner.write_run_dir = failing_write
        assert client.post(f"/api/sessions/{session_id}/control", json={"action": "start"}).status_code == 200
        state = _wait_until(
            lambda: (lambda s: s if s["status"] in ("finished", "error") else None)(
                client.get(f"/api/sessions/{session_id}/state").json()
            )
        )
        assert state["status"] == "error"
        assert state["error"] and "failed to save run" in state["error"]
        assert str(runs_dir) not in state["error"]
        raw = client.get(f"/api/sessions/{session_id}/state")
        assert str(runs_dir) not in raw.text
        _strict_json_loads(raw.text)


def test_json_recursion_and_body_size_limits(client, app):
    # Deeply nested JSON is a client error, not a 500.
    deep = "[" * 50_000 + "]" * 50_000
    response = client.post(
        "/api/sessions", content=deep, headers={"content-type": "application/json"}
    )
    assert response.status_code == 400
    assert "detail" in response.json()

    # Declared oversized Content-Length is rejected before JSON parsing.
    oversized = json.dumps(
        {"scenario_id": "01_inertia", "steps": 1, "pad": "x" * (MAX_BODY_BYTES + 100)}
    )
    response = client.post(
        "/api/sessions", content=oversized, headers={"content-type": "application/json"}
    )
    assert response.status_code == 413
    assert response.json().get("detail") == "request body too large"
    assert response.headers.get("x-frame-options") == "DENY"

    # Chunked/streaming oversized body without Content-Length is also rejected.
    async def send_chunked():
        transport = httpx.ASGITransport(app=app)
        async with httpx.AsyncClient(transport=transport, base_url="http://testserver") as ac:
            async def chunks():
                for _ in range(4):
                    yield b"x" * (1024 * 1024)

            return await ac.post(
                "/api/sessions",
                content=chunks(),
                headers={"content-type": "application/json"},
            )

    chunked_response = asyncio.run(send_chunked())
    assert chunked_response.status_code == 413
    assert chunked_response.json().get("detail") == "request body too large"
    assert chunked_response.headers.get("x-frame-options") == "DENY"

    # Normal small JSON bodies still work.
    assert (
        client.post("/api/sessions", json={"scenario_id": "01_inertia", "steps": 1}).status_code
        == 200
    )


def test_cli_web_banner_flushed_immediately(tmp_path: Path):
    import os as _os
    import re
    import select
    import urllib.request

    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as probe:
        probe.bind(("127.0.0.1", 0))
        port = probe.getsockname()[1]
    proc = subprocess.Popen(
        [
            sys.executable,
            "-B",
            "-m",
            "duivyengine",
            "web",
            "--host",
            "127.0.0.1",
            "--port",
            str(port),
            "--no-browser",
            "--root",
            str(tmp_path),
            "--runs-dir",
            str(tmp_path / "runs_banner"),
        ],
        cwd=str(PACKAGE_DIR),
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        bufsize=0,
    )
    try:
        buffer = b""
        deadline = time.monotonic() + 10.0
        while time.monotonic() < deadline and b"Ctrl+C" not in buffer:
            ready, _, _ = select.select([proc.stdout], [], [], 0.25)
            if ready:
                chunk = _os.read(proc.stdout.fileno(), 4096)
                if not chunk:
                    break
                buffer += chunk
        output = buffer.decode("utf-8", "replace")
        assert "DuIvyEngine web serving at http://127.0.0.1:" in output, output
        assert "Ctrl+C" in output, output
        assert proc.poll() is None
        match = re.search(r"http://127\.0\.0\.1:(\d+)", output)
        assert match is not None
        actual_port = int(match.group(1))
        health_payload = None
        health_deadline = time.monotonic() + 8.0
        while time.monotonic() < health_deadline:
            try:
                with urllib.request.urlopen(
                    f"http://127.0.0.1:{actual_port}/api/health", timeout=2
                ) as response:
                    if response.status == 200:
                        health_payload = json.loads(response.read().decode("utf-8"))
                        break
            except Exception:
                time.sleep(0.05)
        assert health_payload is not None and health_payload["status"] == "ok"
    finally:
        proc.terminate()
        try:
            proc.wait(timeout=5)
        except subprocess.TimeoutExpired:
            proc.kill()
            proc.wait(timeout=5)


def test_cli_web_host_normalization_and_ipv6_banner(tmp_path: Path, monkeypatch, capsys):
    import uvicorn

    import duivyengine.__main__ as cli

    assert cli._normalize_host("[::1]") == "::1"
    assert cli._validate_bind_host("[::1]") == "::1"
    assert cli._is_loopback_host("[::1]") is True
    wildcard_urls = cli._access_urls("::", 8888)
    assert "http://[::1]:8888" in wildcard_urls
    assert "http://127.0.0.1:8888" in wildcard_urls

    calls: dict = {}
    monkeypatch.setattr(uvicorn, "run", lambda application, **kwargs: calls.update(kwargs))
    monkeypatch.setattr(cli, "_schedule_browser_open", lambda *args, **kwargs: None)
    monkeypatch.setattr(cli, "_free_port", lambda host, port, tries=10: port)

    rc = main(
        [
            "web",
            "--host",
            "[::1]",
            "--port",
            "8898",
            "--no-browser",
            "--root",
            str(tmp_path),
            "--runs-dir",
            str(tmp_path / "runs_v6"),
        ]
    )
    assert rc == 0
    out = capsys.readouterr().out
    assert "http://[::1]:8898" in out
    assert calls["host"] == "::1"

    calls.clear()
    rc = main(
        [
            "web",
            "--host",
            "::",
            "--port",
            "8899",
            "--no-browser",
            "--root",
            str(tmp_path),
            "--runs-dir",
            str(tmp_path / "runs_v6"),
        ]
    )
    assert rc == 0
    out = capsys.readouterr().out
    assert "http://[::1]:8899" in out
    assert "http://127.0.0.1:8899" in out
    assert calls["host"] == "::"


def test_local_ipv6_excludes_link_local(monkeypatch):
    import duivyengine.__main__ as cli

    fake_infos = [
        (socket.AF_INET6, socket.SOCK_STREAM, 6, "", ("fe80::1", 0, 0, 0)),
        (socket.AF_INET6, socket.SOCK_STREAM, 6, "", ("2001:db8::1", 0, 0, 0)),
    ]
    monkeypatch.setattr(cli, "_getaddrinfo_safe", lambda host, port, family=0: fake_infos)
    addresses = cli._local_ipv6s()
    assert "2001:db8::1" in addresses
    assert "fe80::1" not in addresses


# ---------------------------------------------------------------------------
# Unified demo timeline / demo_fps
# ---------------------------------------------------------------------------
def test_demo_fps_defaults_and_validation(client):
    from duivyengine.web.backend.limits import resolve_demo_fps

    assert resolve_demo_fps(None, {}) == 8
    assert resolve_demo_fps(None, {"demo_fps": 12}) == 12

    scenario = _scenario_public("01_inertia")
    run = scenario["run"]
    stride = int(run["frame_stride"])
    expected_default = run.get("demo_fps", 8)
    created = client.post("/api/sessions", json={"scenario_id": "01_inertia", "steps": 20})
    assert created.status_code == 200
    payload = created.json()
    assert payload["demo_fps"] == expected_default
    assert payload["frame_stride"] == stride
    assert payload["total_frames"] == 1 + math.ceil(20 / stride)
    state = client.get(f"/api/sessions/{payload['session_id']}/state").json()
    assert state["demo_fps"] == expected_default
    assert state["frame_stride"] == stride
    assert state["total_frames"] == payload["total_frames"]

    for value, expected in ((0, 0), (60, 60), (12.5, 12.5)):
        response = client.post(
            "/api/sessions",
            json={"scenario_id": "01_inertia", "steps": 1, "demo_fps": value},
        )
        assert response.status_code == 200, (value, response.text)
        assert response.json()["demo_fps"] == expected
        assert (
            client.get(f"/api/sessions/{response.json()['session_id']}/state").json()["demo_fps"]
            == expected
        )

    for bad in (-1, 61, 60.001, 1000, "8", True, False, [8], {"fps": 8}):
        response = client.post(
            "/api/sessions",
            json={"scenario_id": "01_inertia", "steps": 1, "demo_fps": bad},
        )
        assert response.status_code == 400, (bad, response.status_code, response.text)
        assert "demo_fps" in response.json()["detail"]
    for bad in (float("nan"), float("inf")):
        response = client.post(
            "/api/sessions",
            content=json.dumps({"scenario_id": "01_inertia", "steps": 1, "demo_fps": bad}),
            headers={"content-type": "application/json"},
        )
        assert response.status_code == 400
        assert "demo_fps" in response.json()["detail"]


def test_demo_timeline_pacing_alignment_and_archive(client, runs_dir: Path):
    scenario = _scenario_public("01_inertia")
    stride = int(scenario["run"]["frame_stride"])
    steps = stride * 6
    total_frames = 7

    created = client.post(
        "/api/sessions",
        json={"scenario_id": "01_inertia", "steps": steps, "seed": 1, "demo_fps": 20},
    )
    assert created.status_code == 200
    payload = created.json()
    session_id = payload["session_id"]
    assert payload["frame_stride"] == stride
    assert payload["total_frames"] == total_frames
    assert payload["demo_fps"] == 20

    assert client.post(f"/api/sessions/{session_id}/control", json={"action": "start"}).json() == {"ok": True}
    started = time.monotonic()
    observed_counts: list[int] = []
    while True:
        state = client.get(f"/api/sessions/{session_id}/state").json()
        assert state["frame_count"] == len(state["samples"])
        observed_counts.append(state["frame_count"])
        if state["status"] in ("finished", "error"):
            break
        time.sleep(0.01)
    elapsed = time.monotonic() - started
    assert state["status"] == "finished", state.get("error")
    assert elapsed >= 0.2, elapsed
    assert elapsed < 2.5, elapsed
    assert state["frame_count"] == state["total_frames"] == total_frames
    assert state["frame_index"] == total_frames - 1
    assert len(state["samples"]) == total_frames
    assert observed_counts == sorted(observed_counts)
    assert observed_counts[-1] == total_frames
    assert observed_counts[0] == 1

    run_id = state["run_id"]
    run_dir = runs_dir / run_id
    run_json = _strict_json_loads((run_dir / "run.json").read_text(encoding="utf-8"))
    observables = _strict_json_loads(
        (run_dir / "observables.json").read_text(encoding="utf-8")
    )
    pdb_text = (run_dir / "trajectory.pdb").read_text(encoding="utf-8")
    assert run_json["n_frames"] == run_json["n_samples"] == total_frames
    assert len(observables) == total_frames
    assert pdb_text.count("ENDMDL") == total_frames

    # demo_fps=0 is the unthrottled fast path over the same timeline.
    created_fast = client.post(
        "/api/sessions",
        json={"scenario_id": "01_inertia", "steps": steps, "seed": 1, "demo_fps": 0},
    )
    assert created_fast.status_code == 200
    fast_id = created_fast.json()["session_id"]
    fast_started = time.monotonic()
    assert client.post(f"/api/sessions/{fast_id}/control", json={"action": "start"}).status_code == 200
    fast_state = _wait_until(
        lambda: (lambda s: s if s["status"] in ("finished", "error") else None)(
            client.get(f"/api/sessions/{fast_id}/state").json()
        )
    )
    fast_elapsed = time.monotonic() - fast_started
    assert fast_state["status"] == "finished"
    assert fast_state["frame_count"] == total_frames
    assert len(fast_state["samples"]) == total_frames
    assert fast_elapsed < 0.15, fast_elapsed
    assert fast_elapsed < elapsed


def test_set_fps_control_updates_state_and_pacing(client):
    scenario = _scenario_public("01_inertia")
    stride = int(scenario["run"]["frame_stride"])
    steps = stride * 10

    created = client.post(
        "/api/sessions",
        json={"scenario_id": "01_inertia", "steps": steps, "seed": 1, "demo_fps": 1},
    )
    assert created.status_code == 200
    session_id = created.json()["session_id"]
    assert created.json()["demo_fps"] == 1

    response = client.post(
        f"/api/sessions/{session_id}/control", json={"action": "set_fps", "fps": 24}
    )
    assert response.status_code == 200 and response.json() == {"ok": True}
    assert client.get(f"/api/sessions/{session_id}/state").json()["demo_fps"] == 24
    # `value` alias is accepted as well.
    assert (
        client.post(
            f"/api/sessions/{session_id}/control", json={"action": "set_fps", "value": 12}
        ).status_code
        == 200
    )
    assert client.get(f"/api/sessions/{session_id}/state").json()["demo_fps"] == 12

    for bad in (-1, 61, 60.5, "12", True, None, [12]):
        response = client.post(
            f"/api/sessions/{session_id}/control", json={"action": "set_fps", "fps": bad}
        )
        assert response.status_code == 400, (bad, response.status_code, response.text)
        assert "demo_fps" in response.json()["detail"]
    assert (
        client.post(f"/api/sessions/{session_id}/control", json={"action": "set_fps"}).status_code
        == 400
    )
    assert (
        client.post(
            f"/api/sessions/{session_id}/control",
            content=json.dumps({"action": "set_fps", "fps": float("nan")}),
            headers={"content-type": "application/json"},
        ).status_code
        == 400
    )

    # Live change from 1 fps -> 0 releases the pacing wait and finishes quickly.
    live = client.post(
        "/api/sessions",
        json={"scenario_id": "01_inertia", "steps": steps, "seed": 1, "demo_fps": 1},
    ).json()["session_id"]
    assert client.post(f"/api/sessions/{live}/control", json={"action": "start"}).status_code == 200
    time.sleep(0.05)
    waiting = client.get(f"/api/sessions/{live}/state").json()
    assert waiting["status"] == "running" and waiting["demo_fps"] == 1
    assert waiting["step"] == 0 and waiting["frame_count"] == 1
    changed = time.monotonic()
    response = client.post(f"/api/sessions/{live}/control", json={"action": "set_fps", "fps": 0})
    assert response.status_code == 200
    final = _wait_until(
        lambda: (lambda s: s if s["status"] in ("finished", "error") else None)(
            client.get(f"/api/sessions/{live}/state").json()
        )
    )
    change_elapsed = time.monotonic() - changed
    assert final["status"] == "finished"
    assert final["demo_fps"] == 0
    assert final["frame_count"] == final["total_frames"] == 11
    assert len(final["samples"]) == 11
    assert change_elapsed < 0.5, change_elapsed

    # set_fps while paused updates state; resume remains immediate and finishes.
    paused_id = client.post(
        "/api/sessions",
        json={"scenario_id": "01_inertia", "steps": stride * 2, "seed": 1, "demo_fps": 1},
    ).json()["session_id"]
    assert client.post(f"/api/sessions/{paused_id}/control", json={"action": "start"}).status_code == 200
    assert client.post(f"/api/sessions/{paused_id}/control", json={"action": "pause"}).status_code == 200
    paused_state = client.get(f"/api/sessions/{paused_id}/state").json()
    assert paused_state["status"] == "paused" and paused_state["demo_fps"] == 1
    assert (
        client.post(
            f"/api/sessions/{paused_id}/control", json={"action": "set_fps", "fps": 30}
        ).status_code
        == 200
    )
    paused_state = client.get(f"/api/sessions/{paused_id}/state").json()
    assert paused_state["status"] == "paused" and paused_state["demo_fps"] == 30
    assert (
        client.post(
            f"/api/sessions/{paused_id}/control", json={"action": "set_fps", "fps": 0}
        ).status_code
        == 200
    )
    assert client.post(f"/api/sessions/{paused_id}/control", json={"action": "resume"}).status_code == 200
    finished = _wait_until(
        lambda: (lambda s: s if s["status"] in ("finished", "error") else None)(
            client.get(f"/api/sessions/{paused_id}/state").json()
        )
    )
    assert finished["status"] == "finished"
    assert finished["frame_count"] == finished["total_frames"] == 3
    assert finished["demo_fps"] == 0

    # Terminal sessions store the updated value for state visibility.
    assert (
        client.post(
            f"/api/sessions/{paused_id}/control", json={"action": "set_fps", "fps": 15}
        ).status_code
        == 200
    )
    assert client.get(f"/api/sessions/{paused_id}/state").json()["demo_fps"] == 15


def test_session_custom_frame_stride_alignment_and_archive(client, runs_dir: Path):
    response = client.post(
        "/api/sessions",
        json={"scenario_id": "03_bond", "steps": 10, "frame_stride": 4, "demo_fps": 0},
    )
    assert response.status_code == 200, response.text
    payload = response.json()
    assert payload["total_steps"] == 10
    assert payload["frame_stride"] == 4
    assert payload["total_frames"] == 1 + math.ceil(10 / 4) == 4
    session_id = payload["session_id"]
    state = client.get(f"/api/sessions/{session_id}/state").json()
    assert state["frame_stride"] == 4 and state["total_frames"] == 4
    assert state["status"] == "ready" and len(state["samples"]) == 1

    assert (
        client.post(f"/api/sessions/{session_id}/control", json={"action": "start"}).status_code
        == 200
    )
    final_state = _wait_until(
        lambda: (lambda current: current if current["status"] in ("finished", "error") else None)(
            client.get(f"/api/sessions/{session_id}/state").json()
        )
    )
    assert final_state["status"] == "finished", final_state.get("error")
    assert final_state["step"] == 10
    assert final_state["frame_count"] == final_state["total_frames"] == 4
    assert final_state["frame_index"] == 3
    assert len(final_state["samples"]) == 4
    assert [sample["step"] for sample in final_state["samples"]] == [0, 4, 8, 10]

    run_dir = runs_dir / final_state["run_id"]
    run_json = _strict_json_loads((run_dir / "run.json").read_text(encoding="utf-8"))
    assert run_json["frame_stride"] == 4 and run_json["sample_stride"] == 4
    assert run_json["n_frames"] == run_json["n_samples"] == 4
    observables = _strict_json_loads(
        (run_dir / "observables.json").read_text(encoding="utf-8")
    )
    assert len(observables) == 4
    assert (run_dir / "trajectory.pdb").read_text(encoding="utf-8").count("ENDMDL") == 4

    # Omitting frame_stride keeps the scenario default (03_bond default is 10 steps/frame).
    default_response = client.post(
        "/api/sessions",
        json={"scenario_id": "03_bond", "steps": 20, "demo_fps": 0},
    )
    assert default_response.status_code == 200, default_response.text
    assert default_response.json()["frame_stride"] == 10
    assert default_response.json()["total_frames"] == 3


def test_external_content_sample_stride_override_and_demo_fps(tmp_path: Path):
    source = PACKAGE_DIR / "duivyengine" / "content" / "lessons" / "01_inertia"
    scenario = json.loads((source / "scenario.json").read_text(encoding="utf-8"))
    lesson = json.loads((source / "lesson.json").read_text(encoding="utf-8"))
    scenario["id"] = "ext_demo"
    scenario["title"] = "External Demo Timeline"
    scenario["order"] = 999
    scenario["run"].update({"steps": 20, "sample_stride": 1, "frame_stride": 5, "demo_fps": 12})
    lesson["id"] = "ext_demo"
    lesson["title"] = "External Demo Timeline"
    lesson["order"] = 999

    ext_root = tmp_path / "ext_content"
    lesson_dir = ext_root / "lessons" / "ext_demo"
    lesson_dir.mkdir(parents=True)
    (lesson_dir / "scenario.json").write_text(
        json.dumps(scenario, ensure_ascii=False), encoding="utf-8"
    )
    (lesson_dir / "lesson.json").write_text(
        json.dumps(lesson, ensure_ascii=False), encoding="utf-8"
    )

    app = create_app(
        content_dirs=[ext_root],
        runs_dir=tmp_path / "runs_ext",
        root=str(tmp_path),
    )
    with TestClient(app) as client:
        scenarios = client.get("/api/scenarios").json()["scenarios"]
        ext = next(item for item in scenarios if item["id"] == "ext_demo")
        assert ext["run"]["sample_stride"] == 1
        assert ext["run"]["frame_stride"] == 5
        assert ext["run"]["demo_fps"] == 12

        created = client.post("/api/sessions", json={"scenario_id": "ext_demo", "steps": 20})
        assert created.status_code == 200, created.text
        payload = created.json()
        assert payload["frame_stride"] == 5
        assert payload["total_frames"] == 5
        assert payload["demo_fps"] == 12

        # Backend forces sample_stride == frame_stride even though the scenario says 1 vs 5.
        session_id = payload["session_id"]
        assert client.post(f"/api/sessions/{session_id}/control", json={"action": "step"}).status_code == 200
        state = client.get(f"/api/sessions/{session_id}/state").json()
        assert state["status"] == "paused" and state["step"] == 5
        assert state["frame_index"] == 1 and state["frame_count"] == 2
        assert len(state["samples"]) == 2

        fast = client.post(
            "/api/sessions",
            json={"scenario_id": "ext_demo", "steps": 20, "demo_fps": 0},
        )
        assert fast.status_code == 200, fast.text
        fast_id = fast.json()["session_id"]
        assert client.post(f"/api/sessions/{fast_id}/control", json={"action": "start"}).status_code == 200
        final = _wait_until(
            lambda: (lambda s: s if s["status"] in ("finished", "error") else None)(
                client.get(f"/api/sessions/{fast_id}/state").json()
            )
        )
        assert final["status"] == "finished", final.get("error")
        assert final["frame_count"] == final["total_frames"] == 5
        assert len(final["samples"]) == 5
        run_dir = tmp_path / "runs_ext" / final["run_id"]
        observables = _strict_json_loads(
            (run_dir / "observables.json").read_text(encoding="utf-8")
        )
        pdb_text = (run_dir / "trajectory.pdb").read_text(encoding="utf-8")
        run_json = _strict_json_loads((run_dir / "run.json").read_text(encoding="utf-8"))
        assert len(observables) == 5
        assert pdb_text.count("ENDMDL") == 5
        assert run_json["n_samples"] == run_json["n_frames"] == 5


# ---------------------------------------------------------------------------
# Run path browser (GET /api/runs/browse)
# ---------------------------------------------------------------------------
def test_browse_runs_default_navigation_and_listing(tmp_path: Path):
    runs_dir = tmp_path / "runs_browse"
    runs_dir.mkdir()
    alpha = runs_dir / "alpha"
    beta = runs_dir / "Beta"
    gamma = runs_dir / "gamma"
    mixed = runs_dir / "mixed_case"
    hidden = runs_dir / ".hidden_run"
    for directory in (alpha, beta, gamma, mixed, hidden):
        directory.mkdir()
    (beta / "run.json").write_text("{}", encoding="utf-8")
    (mixed / "Run.json").write_text("{}", encoding="utf-8")
    (hidden / "run.json").write_text("{}", encoding="utf-8")
    (runs_dir / "notes.txt").write_text("x", encoding="utf-8")
    (beta / "data.txt").write_text("not a dir", encoding="utf-8")

    app = create_app(runs_dir=runs_dir, root="")
    with TestClient(app) as client:
        response = client.get("/api/runs/browse")
        assert response.status_code == 200
        data = response.json()
        assert data["path"] == str(runs_dir.resolve())
        assert data["parent"] == str(runs_dir.resolve().parent)
        assert data["root"] == ""
        assert data["restricted"] is False
        assert data["has_run"] is False
        assert data["truncated"] is False
        names = [item["name"] for item in data["dirs"]]
        assert names == ["alpha", "Beta", "gamma", "mixed_case"]
        by_name = {item["name"]: item for item in data["dirs"]}
        assert by_name["Beta"]["has_run"] is True
        assert by_name["Beta"]["path"] == str(beta.resolve())
        assert by_name["alpha"]["has_run"] is False
        assert by_name["mixed_case"]["has_run"] is False
        assert ".hidden_run" not in names
        assert "notes.txt" not in names
        assert all(Path(item["path"]).is_absolute() for item in data["dirs"])

        beta_response = client.get("/api/runs/browse", params={"path": str(beta)})
        assert beta_response.status_code == 200
        beta_data = beta_response.json()
        assert beta_data["path"] == str(beta.resolve())
        assert beta_data["parent"] == str(runs_dir.resolve())
        assert beta_data["has_run"] is True
        assert beta_data["dirs"] == []

        file_response = client.get(
            "/api/runs/browse", params={"path": str(beta / "run.json")}
        )
        assert file_response.status_code == 200
        assert file_response.json()["path"] == str(beta.resolve())
        assert file_response.json()["has_run"] is True

        alpha_data = client.get("/api/runs/browse", params={"path": str(alpha)}).json()
        assert alpha_data["has_run"] is False
        assert (
            client.get("/api/runs/browse", params={"path": ""}).json()["path"]
            == str(runs_dir.resolve())
        )
        bad_file = client.get("/api/runs/browse", params={"path": str(beta / "data.txt")})
        assert bad_file.status_code == 400 and "detail" in bad_file.json()
        assert (
            client.get("/api/runs/browse", params={"path": str(mixed)}).json()["has_run"]
            is False
        )
        missing = client.get(
            "/api/runs/browse", params={"path": str(tmp_path / "does_not_exist")}
        )
        assert missing.status_code == 400 and "detail" in missing.json()

        delta = runs_dir / "delta"
        delta.mkdir()
        (delta / "run.json").write_text("{}", encoding="utf-8")
        updated = client.get("/api/runs/browse").json()
        assert [item["name"] for item in updated["dirs"]] == [
            "alpha",
            "Beta",
            "delta",
            "gamma",
            "mixed_case",
        ]
        assert next(item for item in updated["dirs"] if item["name"] == "delta")["has_run"] is True


def test_browse_runs_root_confinement_and_symlinks(tmp_path: Path):
    root = tmp_path / "browse_root"
    root.mkdir()
    runs = root / "runs"
    runs.mkdir()
    child_run = runs / "child_run"
    child_run.mkdir()
    (child_run / "run.json").write_text("{}", encoding="utf-8")
    good = root / "good_run"
    good.mkdir()
    (good / "run.json").write_text("{}", encoding="utf-8")
    hidden = root / ".hidden"
    hidden.mkdir()
    (hidden / "run.json").write_text("{}", encoding="utf-8")
    symrun = root / "symrun"
    symrun.mkdir()
    outside = tmp_path / "browse_outside"
    outside.mkdir()
    (outside / "run.json").write_text("{}", encoding="utf-8")
    (symrun / "run.json").symlink_to(outside / "run.json")
    (root / "escape").symlink_to(outside, target_is_directory=True)
    (root / "internal_link").symlink_to(good, target_is_directory=True)
    loopdir = root / "loop"
    loopdir.symlink_to(loopdir)

    app = create_app(runs_dir=runs, root=str(root))
    with TestClient(app, raise_server_exceptions=False) as client:
        default = client.get("/api/runs/browse")
        assert default.status_code == 200
        data = default.json()
        assert data["path"] == str(runs.resolve())
        assert data["root"] == str(root.resolve())
        assert data["restricted"] is True
        assert data["parent"] == str(root.resolve())
        assert data["has_run"] is False
        assert [item["name"] for item in data["dirs"]] == ["child_run"]
        assert data["dirs"][0]["has_run"] is True

        root_response = client.get("/api/runs/browse", params={"path": str(root)})
        assert root_response.status_code == 200
        root_data = root_response.json()
        names = [item["name"] for item in root_data["dirs"]]
        assert names == ["good_run", "runs", "symrun"]
        assert "escape" not in names
        assert "internal_link" not in names
        assert ".hidden" not in names
        assert "loop" not in names
        by_name = {item["name"]: item for item in root_data["dirs"]}
        assert by_name["good_run"]["has_run"] is True
        assert by_name["runs"]["has_run"] is False
        assert by_name["symrun"]["has_run"] is False
        assert root_data["parent"] is None
        assert root_data["has_run"] is False
        symrun_data = client.get("/api/runs/browse", params={"path": str(symrun)}).json()
        assert symrun_data["has_run"] is False

        (root / "run.json").write_text("{}", encoding="utf-8")
        assert client.get("/api/runs/browse", params={"path": str(root)}).json()["has_run"] is True

        for target in (
            outside,
            tmp_path,
            root / ".." / "browse_outside",
            root / "escape",
            root / "escape" / "run.json",
        ):
            response = client.get("/api/runs/browse", params={"path": str(target)})
            assert response.status_code == 403, (target, response.status_code, response.text)
            assert str(outside) not in response.text
        assert (
            client.get(
                "/api/runs/browse",
                params={"path": str(tmp_path / "browse_root_outside_missing")},
            ).status_code
            == 403
        )
        assert (
            client.get("/api/runs/browse", params={"path": str(root / "missing")}).status_code
            == 400
        )
        (root / "plain.txt").write_text("x", encoding="utf-8")
        assert (
            client.get(
                "/api/runs/browse", params={"path": str(root / "plain.txt")}
            ).status_code
            == 400
        )
        run_json_response = client.get(
            "/api/runs/browse", params={"path": str(root / "run.json")}
        )
        assert run_json_response.status_code == 200
        assert run_json_response.json()["path"] == str(root.resolve())
        assert run_json_response.json()["parent"] is None
        assert (
            client.get(
                "/api/runs/browse", params={"path": str(symrun / "run.json")}
            ).status_code
            == 403
        )
        assert client.get("/api/runs/browse", params={"path": str(loopdir)}).status_code == 400

        child_data = client.get("/api/runs/browse", params={"path": str(good)}).json()
        assert child_data["path"] == str(good.resolve())
        assert child_data["parent"] == str(root.resolve())
        assert child_data["has_run"] is True

    outside_runs = tmp_path / "browse_outside_runs"
    outside_runs.mkdir()
    (outside_runs / "x").mkdir()
    app_outside_runs = create_app(runs_dir=outside_runs, root=str(root))
    with TestClient(app_outside_runs) as client:
        fallback = client.get("/api/runs/browse").json()
        assert fallback["path"] == str(root.resolve())
        assert fallback["parent"] is None
        assert fallback["restricted"] is True
        assert "x" not in [item["name"] for item in fallback["dirs"]]

    missing_runs = create_app(runs_dir=root / "no_such_runs", root=str(root))
    with TestClient(missing_runs) as client:
        assert client.get("/api/runs/browse").json()["path"] == str(root.resolve())


def test_browse_runs_loopback_and_remote_policy(tmp_path: Path):
    runs_dir = tmp_path / "browse_loop_runs"
    runs_dir.mkdir()
    (runs_dir / "child").mkdir()
    root = tmp_path / "browse_remote_root"
    root.mkdir()
    (root / "inside").mkdir()

    open_app = create_app(runs_dir=runs_dir, root="")
    with TestClient(open_app) as client:
        response = client.get("/api/runs/browse")
        assert response.status_code == 200
        data = response.json()
        assert data["path"] == str(runs_dir.resolve())
        assert data["root"] == ""
        assert data["restricted"] is False
        unrestricted = client.get("/api/runs/browse", params={"path": str(tmp_path)})
        assert unrestricted.status_code == 200
        assert unrestricted.json()["path"] == str(tmp_path.resolve())
        assert unrestricted.json()["parent"] == str(tmp_path.resolve().parent)
        filesystem_root = client.get("/api/runs/browse", params={"path": "/"})
        assert filesystem_root.status_code == 200
        assert filesystem_root.json()["parent"] is None
        assert filesystem_root.json()["restricted"] is False

    missing_runs = create_app(runs_dir=tmp_path / "browse_missing_runs", root="")
    with TestClient(missing_runs) as client:
        response = client.get("/api/runs/browse")
        assert response.status_code == 200
        assert Path(response.json()["path"]).is_dir()
        assert response.json()["restricted"] is False

    with TestClient(open_app, client=("203.0.113.5", 12345)) as remote:
        denied = remote.get("/api/runs/browse")
        assert denied.status_code == 403
        detail = denied.json()["detail"]
        assert "root" in detail.lower() and "loopback" in detail.lower()
        assert (
            remote.get("/api/runs/browse", params={"path": str(tmp_path)}).status_code
            == 403
        )

    root_app = create_app(runs_dir=runs_dir, root=str(root))
    with TestClient(root_app, client=("203.0.113.5", 12345)) as remote:
        allowed = remote.get("/api/runs/browse")
        assert allowed.status_code == 200
        data = allowed.json()
        assert data["path"] == str(root.resolve())
        assert data["root"] == str(root.resolve())
        assert data["restricted"] is True
        assert data["parent"] is None
        assert [item["name"] for item in data["dirs"]] == ["inside"]
        assert (
            remote.get("/api/runs/browse", params={"path": str(tmp_path)}).status_code
            == 403
        )
        assert (
            remote.get(
                "/api/runs/browse", params={"path": str(root / "inside")}
            ).status_code
            == 200
        )


def test_browse_runs_sorting_truncation_and_invalid_paths(
    tmp_path: Path, monkeypatch
):
    from duivyengine.web.backend import session as session_module

    many = tmp_path / "browse_many"
    many.mkdir()
    for name in ("zeta", "Alpha", "beta", "Delta", "epsilon", "gamma"):
        (many / name).mkdir()
    app = create_app(runs_dir=many, root="")
    with TestClient(app) as client:
        full = client.get("/api/runs/browse").json()
        assert [item["name"] for item in full["dirs"]] == [
            "Alpha",
            "beta",
            "Delta",
            "epsilon",
            "gamma",
            "zeta",
        ]
        assert full["truncated"] is False

        monkeypatch.setattr(session_module, "MAX_BROWSE_ENTRIES", 3)
        cut = client.get("/api/runs/browse").json()
        assert cut["truncated"] is True
        assert [item["name"] for item in cut["dirs"]] == ["Alpha", "beta", "Delta"]

        monkeypatch.setattr(session_module, "MAX_BROWSE_ENTRIES", 6)
        exact = client.get("/api/runs/browse").json()
        assert exact["truncated"] is False
        assert len(exact["dirs"]) == 6

    root = tmp_path / "browse_invalid_root"
    root.mkdir()
    strict = create_app(runs_dir=root, root=str(root))
    with TestClient(strict, raise_server_exceptions=False) as client:
        for raw in ("abc\x00def", "~no_such_user_for_browse_xyz", "a" * 5000):
            response = client.get("/api/runs/browse", params={"path": raw})
            assert response.status_code == 400, (raw[:20], response.status_code, response.text)
            assert "detail" in response.json()
            assert str(root) not in response.text
