import json
import re
import threading
from pathlib import Path
from queue import Queue
from typing import cast

import openai

from game_chat_room.client.main import Client

CLIENT_METHODS = [
    "get_memory",
]

class AIClient(Client):
    def __init__(self) -> None:
        super().__init__()
        self._load_setting()
        if (
            "base_url" not in self.setting
            or "api_key" not in self.setting
            or "model" not in self.setting
            or "prompt" not in self.setting
        ):
            raise ValueError(
                "Missing base_url or api_key or model or prompt in setting.json"
            )
        self.memories_path = Path("memories")
        self.memories = self.load_memories()
        self.ai_model: AI = AI()
        self.queue: Queue[str] = Queue()
        self.timer: threading.Timer | None = threading.Timer(1.0, self.process_queue)
        self.queue.put(
            self.setting["prompt"] + f"基础信息:{self.get_memories('basic')[2]}\n",
        )
        self.sio.on("message", self.on_message)

    def run(self) -> None:
        assert self.timer is not None
        self.timer.start()
        try:
            self.sio.wait()
        except KeyboardInterrupt:
            self.sio.disconnect()
            self.ai_model.print_usage()

    def on_message(self, data: str) -> None:
        self.queue.put(data)
        if self.timer is None or not self.timer.is_alive():
            self.timer = threading.Timer(3.0, self.process_queue)
            self.timer.start()
        print(f"AI Client received message: {data}")

    def process_queue(self) -> None:
        messages: list[str] = []
        while not self.queue.empty():
            messages.append(self.queue.get())
        if messages:
            prompt = (
                "\n".join(messages) + f"\n你的记忆有:\n{
                    '\n'.join(
                        [f'{m[0]}: {m[1]}' for m in self.memories],
                    )
                }\n"
                f"请根据这些信息进行回复。"
            )
            while True:
                response = self.ai_model.response(prompt)
                try:
                    data = json.loads(response)
                    break
                except json.JSONDecodeError:
                    prompt = "不是有效的JSON，请重新生成。"
            operations = data.get("operations", [])
            server_ops = []
            for op in operations:
                if op["type"] in CLIENT_METHODS:
                    if op["type"] == "get_memory":
                        name = op.get("args")[0]
                        memory = self.get_memories(name)
                        response_t = json.dumps(
                            {
                                "name": memory[0],
                                "description": memory[1],
                                "content": memory[2],
                            },
                            ensure_ascii=False,
                        )
                    self.on_message(response_t)
                else:
                    server_ops.append(op)
            data["operations"] = server_ops
            response = json.dumps(data, ensure_ascii=False)
            self.sio.emit("message", response)

    def load_memories(self) -> list[tuple[str, str, str]]:
        if not self.memories_path.exists():
            print(
                f"memories path {self.memories_path} does not exist"
                ", returning empty list"
            )
            return []
        memories: list[tuple[str, str, str]] = []
        for file in self.memories_path.glob("*.md"):
            print(f"Loading memory from {file}")
            with open(file, encoding="utf-8-sig") as f:
                r = f.read().strip()
                match = re.match(
                    r"### ((?:.)*)\n## 简介\n\n((?:.+\n)*)\n## 正文\n\n((?:.+\n)*)", r
                )
                if match:
                    memories.append((match.group(1), match.group(2), match.group(3)))
        print(f"loaded {len(memories)} memories from {self.memories_path}, {memories}")
        return memories

    def get_memories(self, name: str) -> tuple[str, str, str]:
        return [m for m in self.memories if m[0] == name][0]


class AI:
    def __init__(self) -> None:
        self.setting = self._load_setting()
        self.client = openai.OpenAI(
            api_key=self.setting["api_key"],
            base_url=self.setting["base_url"],
        )
        self.messages: list[dict[str, str]] = []
        self.total_prompt_tokens = 0
        self.total_completion_tokens = 0
        self.total_cached_tokens = 0

    def _load_setting(self) -> dict[str, str]:
        setting_path = Path("setting.json")
        if setting_path.exists():
            with open(setting_path, encoding="utf-8-sig") as f:
                return cast("dict[str, str]", json.load(f))
        raise FileNotFoundError(f"Setting file not found: {setting_path}")

    def response(self, prompt: str) -> str:
        self.messages.append({"role": "user", "content": prompt})
        response = self.client.chat.completions.create(  # type: ignore[call-overload]
            model=self.setting["model"],
            messages=self.messages,
            stream=True,
            stream_options={"include_usage": True},
        )
        print(f"[AI] Prompt: {prompt}\nResponse: ", end="", flush=True)
        content = ""
        for chunk in response:
            if chunk.usage:
                self.total_prompt_tokens += chunk.usage.prompt_tokens
                self.total_completion_tokens += chunk.usage.completion_tokens
                if (
                    chunk.usage.prompt_tokens_details
                    and chunk.usage.prompt_tokens_details.cached_tokens
                ):
                    self.total_cached_tokens += (
                        chunk.usage.prompt_tokens_details.cached_tokens
                    )
            if not chunk.choices:
                continue
            delta = chunk.choices[0].delta.content or ""
            content += delta
            if delta:
                print(f"{delta}", end="", flush=True)
        self.messages.append({"role": "assistant", "content": content})
        return content

    def print_usage(self) -> None:
        total = self.total_prompt_tokens + self.total_completion_tokens
        print(
            f"Token usage: {self.total_prompt_tokens} prompt"
            f" + {self.total_completion_tokens} completion"
            f" = {total} total"
        )
        if self.total_cached_tokens:
            uncached = self.total_prompt_tokens - self.total_cached_tokens
            ratio = self.total_cached_tokens / self.total_prompt_tokens * 100
            print(
                f"  (cached: {self.total_cached_tokens} prompt,"
                f" uncached: {uncached}, rate: {ratio:.1f}%)"
            )
