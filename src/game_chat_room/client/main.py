from __future__ import annotations

import json
import os
import sys
import uuid
from pathlib import Path
from typing import Any, cast

import socketio
from prompt_toolkit import prompt
from prompt_toolkit.patch_stdout import patch_stdout

CLIENT_METHODS: list[str] = [
]


class Client:
    def __init__(self) -> None:
        self.setting = self._load_setting()
        self.sio = socketio.Client()
        self._disconnected = False
        self._register_events()
        server_url = os.environ.get(
            "SERVER_URL",
            self.setting.get("server_url", "http://127.0.0.1:9876"),
        )
        auth = {
            "id": os.environ.get("CLIENT_ID", self.setting.get("id", uuid.uuid4().hex)),
            "name": os.environ.get("CLIENT_NAME", self.setting.get("name", "")),
        }
        self.sio.connect(server_url, auth=auth)

    def _load_setting(self) -> dict[str, str]:
        setting_path = Path("setting.json")
        if setting_path.exists():
            with open(setting_path, encoding="utf-8-sig") as f:
                return cast("dict[str, str]", json.load(f))
        print("[info] no setting.json found, using env vars or auto-generated values")
        return {}

    def _register_events(self) -> None:
        @self.sio.on("message")
        def on_message(data: str) -> None:
            print(f"[message] {data}")

        @self.sio.on("error")
        def on_error(data: str) -> None:
            print(f"[error] {data}")

        @self.sio.event
        def disconnect(*args: Any) -> None:
            print("[disconnect]")
            self._disconnected = True

    def run(self) -> None:
        if sys.stdin.isatty():
            self._run_interactive()
        else:
            self._run_pipe()

    def _run_interactive(self) -> None:
        with patch_stdout():
            while not self._disconnected:
                try:
                    line = prompt("> ")
                except EOFError, KeyboardInterrupt:
                    break
                line = line.strip()
                if not line:
                    continue
                parts = line.split()
                op_type = parts[0]
                args = parts[1:] if len(parts) > 1 else []
                if op_type in CLIENT_METHODS:
                    continue
                self.sio.emit(
                    "message",
                    json.dumps({"operations": [{"type": op_type, "args": args}]}),
                )
        self.sio.disconnect()

    def _run_pipe(self) -> None:
        for line in sys.stdin:
            line = line.strip()
            if not line:
                continue
            try:
                operations = json.loads(line)
            except json.JSONDecodeError as e:
                print(f"[error] invalid JSON: {e}")
                continue
            for op in operations:
                print(f"> {op['type']} {' '.join(op.get('args', []))}")
            self.sio.emit("message", json.dumps({"operations": operations}))
        self.sio.disconnect()


if __name__ == "__main__":
    Client().run()
    print("[info] client exited")
