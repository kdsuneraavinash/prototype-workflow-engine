from __future__ import annotations

import argparse
import asyncio
import json
import subprocess
import sys
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any

from admin.admin import build_task_definitions, build_worker_properties
from connector.rabbitmq import RabbitMQConnector
from models.events import WorkflowSubmissionEvent
from models.input import Input


class WebGuiServer(ThreadingHTTPServer):
    def __init__(
        self, server_address: tuple[str, int], handler_cls: type[WebGuiHandler], *, static_dir: Path, rabbitmq_url: str
    ) -> None:
        super().__init__(server_address, handler_cls)
        self.static_dir = static_dir
        self.rabbitmq_url = rabbitmq_url
        self.worker_processes: dict[str, subprocess.Popen[str]] = {}
        self.engine_process: subprocess.Popen[str] | None = None


class WebGuiHandler(BaseHTTPRequestHandler):
    def _send_json(self, payload: dict[str, Any], status: int = 200) -> None:
        data = json.dumps(payload).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(data)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(data)

    def _send_file(self, path: Path, content_type: str) -> None:
        if not path.exists() or not path.is_file():
            self.send_error(HTTPStatus.NOT_FOUND, "File not found")
            return
        data = path.read_bytes()
        self.send_response(HTTPStatus.OK)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(data)))
        if path.name.endswith(".png"):
            self.send_header("Cache-Control", "no-store")
        else:
            self.send_header("Cache-Control", "no-cache")
        self.end_headers()
        self.wfile.write(data)

    def _read_json(self) -> dict[str, Any]:
        content_length = int(self.headers.get("Content-Length", "0"))
        if content_length == 0:
            return {}
        data = self.rfile.read(content_length)
        return json.loads(data.decode("utf-8"))

    def _handle_index(self) -> None:
        assert isinstance(self.server, WebGuiServer)
        index_path = self.server.static_dir / "index.html"
        self._send_file(index_path, "text/html; charset=utf-8")

    def _handle_static(self, rel_path: str) -> None:
        assert isinstance(self.server, WebGuiServer)
        safe_path = Path(rel_path).as_posix().lstrip("/")
        target = (self.server.static_dir / safe_path).resolve()
        if self.server.static_dir not in target.parents and target != self.server.static_dir:
            self.send_error(HTTPStatus.FORBIDDEN, "Invalid path")
            return
        content_type = "text/plain; charset=utf-8"
        if target.name.endswith(".css"):
            content_type = "text/css; charset=utf-8"
        elif target.name.endswith(".js"):
            content_type = "application/javascript; charset=utf-8"
        elif target.name.endswith(".png"):
            content_type = "image/png"
        self._send_file(target, content_type)

    def _handle_gantt(self) -> None:
        gantt_path = Path("gantt.png")
        if not gantt_path.exists():
            self._send_json({"ok": False, "error": "gantt.png not found"}, status=404)
            return
        self._send_file(gantt_path, "image/png")

    def _validate_input(self, payload: dict[str, Any]) -> Input:
        return Input.model_validate(payload)

    async def _submit_async(self, payload: dict[str, Any]) -> None:
        assert isinstance(self.server, WebGuiServer)
        parsed = self._validate_input(payload)
        task_definitions = build_task_definitions(parsed)
        event = WorkflowSubmissionEvent(tasks=task_definitions)
        connector = RabbitMQConnector(url=self.server.rabbitmq_url)
        await connector.initialize()
        await connector.send_to_engine(event.model_dump_json())
        await connector.close()

    def _start_workers(self, payload: dict[str, Any]) -> dict[str, Any]:
        assert isinstance(self.server, WebGuiServer)
        parsed = self._validate_input(payload)
        worker_specs = build_worker_properties(parsed)

        started: list[str] = []
        already_running: list[str] = []
        for vm_id, props in worker_specs:
            worker_id = f"vm-{vm_id}"
            existing = self.server.worker_processes.get(worker_id)
            if existing is not None and existing.poll() is None:
                already_running.append(worker_id)
                continue
            if existing is not None and existing.poll() is not None:
                self.server.worker_processes.pop(worker_id, None)

            cmd = [
                sys.executable,
                "main.py",
                "config:worker",
                "--config.rabbitmq-url",
                self.server.rabbitmq_url,
                "--config.worker-id",
                worker_id,
                "--config.properties.core-count",
                str(props.core_count),
                "--config.properties.available-memory-gb",
                str(props.available_memory_gb),
                "--config.properties.estimated-cpu-speed-mips",
                str(props.estimated_cpu_speed_mips),
                "--config.properties.estimated-power-consumption-rate",
                str(props.estimated_power_consumption_rate),
            ]
            process = subprocess.Popen[str](cmd)
            self.server.worker_processes[worker_id] = process
            started.append(worker_id)

        return {"started": started, "already_running": already_running}

    def _stop_workers(self) -> dict[str, Any]:
        assert isinstance(self.server, WebGuiServer)
        stopped: list[str] = []
        for worker_id, process in list(self.server.worker_processes.items()):
            if process.poll() is None:
                process.terminate()
                stopped.append(worker_id)
            self.server.worker_processes.pop(worker_id, None)
        return {"stopped": stopped}

    def _start_engine(self, payload: dict[str, Any]) -> dict[str, Any]:
        assert isinstance(self.server, WebGuiServer)
        existing = self.server.engine_process
        if existing is not None and existing.poll() is None:
            return {"already_running": True}
        if existing is not None and existing.poll() is not None:
            self.server.engine_process = None

        algorithm = payload.get("algorithm", "rr")
        cmd = [
            sys.executable,
            "main.py",
            "config:engine",
            "--config.rabbitmq-url",
            self.server.rabbitmq_url,
            "--config.algorithm",
            algorithm,
        ]
        self.server.engine_process = subprocess.Popen[str](cmd)
        return {"started": True, "algorithm": algorithm}

    def _handle_submit(self) -> None:
        try:
            payload = self._read_json()
            asyncio.run(self._submit_async(payload))
        except Exception as exc:  # noqa: BLE001
            self._send_json({"ok": False, "error": str(exc)}, status=400)
            return
        self._send_json({"ok": True})

    def _handle_start_workers(self) -> None:
        try:
            payload = self._read_json()
            result = self._start_workers(payload)
        except Exception as exc:  # noqa: BLE001
            self._send_json({"ok": False, "error": str(exc)}, status=400)
            return
        self._send_json({"ok": True, **result})

    def _handle_stop_workers(self) -> None:
        try:
            result = self._stop_workers()
        except Exception as exc:  # noqa: BLE001
            self._send_json({"ok": False, "error": str(exc)}, status=400)
            return
        self._send_json({"ok": True, **result})

    def _handle_start_engine(self) -> None:
        try:
            payload = self._read_json()
            result = self._start_engine(payload)
        except Exception as exc:  # noqa: BLE001
            self._send_json({"ok": False, "error": str(exc)}, status=400)
            return
        self._send_json({"ok": True, **result})

    def _handle_validate(self) -> None:
        try:
            payload = self._read_json()
            self._validate_input(payload)
        except Exception as exc:  # noqa: BLE001
            self._send_json({"ok": False, "error": str(exc)}, status=400)
            return
        self._send_json({"ok": True})

    def do_GET(self) -> None:  # noqa: N802
        if self.path == "/" or self.path.startswith("/?"):
            self._handle_index()
            return
        if self.path.startswith("/static/"):
            rel_path = self.path.removeprefix("/static/")
            self._handle_static(rel_path)
            return
        if self.path.startswith("/api/gantt"):
            self._handle_gantt()
            return
        self.send_error(HTTPStatus.NOT_FOUND, "Not found")

    def do_POST(self) -> None:  # noqa: N802
        if self.path == "/api/submit":
            self._handle_submit()
            return
        if self.path == "/api/validate":
            self._handle_validate()
            return
        if self.path == "/api/workers/start":
            self._handle_start_workers()
            return
        if self.path == "/api/workers/stop":
            self._handle_stop_workers()
            return
        if self.path == "/api/engine/start":
            self._handle_start_engine()
            return
        self.send_error(HTTPStatus.NOT_FOUND, "Not found")


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Web GUI for workflow submission")
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", type=int, default=8000)
    parser.add_argument("--rabbitmq-url", default="amqp://guest:guest@localhost/")
    parser.add_argument("--static-dir", default=str(Path(__file__).parent / "web"))
    return parser.parse_args()


def main() -> None:
    args = parse_args()
    static_dir = Path(args.static_dir).resolve()
    server = WebGuiServer((args.host, args.port), WebGuiHandler, static_dir=static_dir, rabbitmq_url=args.rabbitmq_url)
    print(f"Web GUI running on http://{args.host}:{args.port}")
    server.serve_forever()


if __name__ == "__main__":
    main()
