from __future__ import annotations

import json
import sys
import uuid
from pathlib import Path
from typing import cast

import socketio


class Client:
    def __init__(self) -> None:
        self.setting = self._load_setting()
        self.sio = socketio.Client()
        self._register_events()
        self.sio.connect(
            "http://127.0.0.1:9876",
            auth={"id": self.setting["id"], "name": self.setting["name"]},
        )

    def _load_setting(self) -> dict[str, str]:
        setting_path = Path(__file__).resolve().parent / "setting.json"
        if setting_path.exists():
            with open(setting_path) as f:
                return cast("dict[str, str]", json.load(f))
        uid = uuid.uuid4().hex
        setting = {"id": uid, "name": uid}
        with open(setting_path, "w") as f:
            json.dump(setting, f, indent=2)
        print(f"[info] auto-generated setting.json: id/name = {uid}")
        return setting

    def _register_events(self) -> None:
        @self.sio.on("sign")
        def on_sign(data: str) -> None:
            print(f"[sign] {data}")

        @self.sio.on("error")
        def on_error(data: str) -> None:
            print(f"[error] {data}")

        @self.sio.event
        def disconnect() -> None:
            print("[disconnect]")
            sys.exit(0)

    def run(self) -> None:
        for line in sys.stdin:
            line = line.strip()
            if not line:
                continue
            try:
                operations = json.loads(line)
            except json.JSONDecodeError as e:
                print(f"[error] invalid JSON: {e}")
                continue
            self.sio.emit("message", json.dumps({"operations": operations}))
        self.sio.disconnect()


if __name__ == "__main__":
    Client().run()
