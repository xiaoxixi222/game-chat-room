from __future__ import annotations

import json
import logging
import os
import random
import uuid
from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import datetime
from enum import Enum, auto
from typing import IO, Any, Literal

import gevent
import socketio
from gevent import pywsgi

from .config import (
    ALLOWED_OPERATIONS_ADMIN,
    ALLOWED_OPERATIONS_BYSTANDER,
    ALLOWED_OPERATIONS_COMMON,
    ALLOWED_OPERATIONS_OWNER,
    IP,
    MANAGER_METHODS,
    PORT,
    RECORDS_DIR,
)
from .message import (
    AddPlayerMessage,
    CloseEyesMessage,
    GestureMessage,
    GetCardMessage,
    Message,
    MessageFeature,
    OpenEyesMessage,
    RemovePlayerMessage,
    SpeakMessage,
)

logger = logging.getLogger("game_chat_room.server")
logger.setLevel(logging.DEBUG)
manager_logger = logging.getLogger("game_chat_room.server.manager")
room_logger = logging.getLogger("game_chat_room.server.room")
player_logger = logging.getLogger("game_chat_room.server.player")
conn_logger = logging.getLogger("game_chat_room.server.connection")


class _LowerLevelFormatter(logging.Formatter):
    def __init__(self, *args: Any, **kwargs: Any) -> None:
        super().__init__(*args, **kwargs)
        self._label = os.environ.get("LOG_LABEL", "")

    def format(self, record: logging.LogRecord) -> str:
        record.levelname = record.levelname.lower()
        msg = super().format(record)
        return f"{self._label}{msg}" if self._label else msg


_fmt = _LowerLevelFormatter(
    fmt="%(asctime)s.%(msecs)03d [%(levelname)s] %(name)s: %(message)s",
    datefmt="%Y-%m-%d %H:%M:%S",
)

_handler = logging.StreamHandler()
_handler.setFormatter(_fmt)
logger.addHandler(_handler)

os.makedirs("log", exist_ok=True)
_file_handler = logging.FileHandler("log/server.log", encoding="utf-8")
_file_handler.setFormatter(_fmt)
logger.addHandler(_file_handler)


class Rights(Enum):
    OWNER = auto()
    ADMIN = auto()
    COMMON = auto()
    BYSTANDER = auto()


@dataclass
class Sign:
    level: Literal["debug", "info", "warning", "error", "message"]
    context: Any
    source: Any
    time: datetime = field(default_factory=datetime.now)


@dataclass
class OperationRecord:
    time: datetime
    player_name: str
    op_type: str
    args: list[Any]
    thinking: str | None
    result: Any


class Connection:
    def __init__(self, player: Player, sid: str, manager: Manager) -> None:
        self.player: Player = player
        self.sid: str = sid
        self.manager: Manager = manager
        self.player.append_sign = self.append_sign

    def __hash__(self) -> int:
        return hash(self.sid)

    def handler(self, data: dict[str, list[dict[str, list[Any]]] | str]) -> None:
        # {"operations":[{"type":"speak", "args":["hello"]}]}
        operations = data.get("operations", [])
        if not isinstance(operations, list):
            print(f"Invalid operations format: {operations}")
            return
        if self.player.room is None:
            right = Rights.BYSTANDER
        else:
            right = self.player.room.get_player_rights(self.player)
        results = {}
        for i, operation in enumerate(operations):
            op_type = operation.get("type")
            args = operation.get("args", [])
            conn_logger.info(
                f"Processing operation {op_type} with args {args} "
                f"for player {self.player.client_id} with rights {right}"
            )

            if not isinstance(op_type, str):
                conn_logger.warning(f"Operation type is not a string: {op_type}")
                results[f"{op_type}_{i}"] = Sign(
                    "error",
                    f"Operation type is not a string: {op_type}",
                    f"{op_type}_{i}",
                )
                continue

            if not (
                (op_type in ALLOWED_OPERATIONS_COMMON and right == Rights.COMMON)
                or (op_type in ALLOWED_OPERATIONS_ADMIN and right == Rights.ADMIN)
                or (op_type in ALLOWED_OPERATIONS_OWNER and right == Rights.OWNER)
                or (
                    op_type in ALLOWED_OPERATIONS_BYSTANDER
                    and right == Rights.BYSTANDER
                )
            ):
                conn_logger.warning(f"Unknown operation type: {op_type}")
                results[f"{op_type}_{i}"] = Sign(
                    "error",
                    f"Unknown operation type: {op_type}",
                    f"{op_type}_{i}",
                )
                continue

            if op_type in MANAGER_METHODS:
                if op_type == "join_room":
                    self.manager.join_room(self.player, args[0] if args else "")
                elif op_type == "leave_room":
                    self.manager.leave_room(self.player)
                elif op_type == "kick_user":
                    if self.player.room is None:
                        self.player.append_sign(
                            Sign(
                                "error",
                                "Player is not in a room.",
                                f"{op_type}_{i}",
                            ),
                        )
                    elif len(args) != 1:
                        self.player.append_sign(
                            Sign(
                                "error",
                                "No player",
                                f"{op_type}_{i}",
                            ),
                        )
                    else:
                        for p in self.player.room.players:
                            if p.name == args[0]:
                                self.player.room.remove_player(
                                    p, f"kick by {self.player.name}"
                                )
                elif op_type == "close_room":
                    if self.player.room is None:
                        self.player.append_sign(
                            Sign(
                                "error",
                                "Player is not in a room.",
                                f"{op_type}_{i}",
                            ),
                        )
                    else:
                        self.manager.remove_room(self.player.room.name)
                elif op_type == "change_right":
                    if self.player.room is not None and len(args) == 2:
                        for p in self.player.room.players:
                            if p.name == args[0]:
                                self.player.room.rights[p.client_id] = getattr(
                                    Rights, args[1]
                                )
                elif op_type == "set_alias":
                    self.player.alias = args[0] if args else ""
                    self.player.append_sign(
                        Sign("info", f"Alias set to {self.player.alias}", "set_alias")
                    )
                elif op_type == "set_room_name":
                    if self.player.room is None:
                        self.player.append_sign(
                            Sign("error", "Not in a room.", "set_room_name")
                        )
                    elif not args:
                        self.player.append_sign(
                            Sign("error", "No room name provided.", "set_room_name")
                        )
                    else:
                        old_name = self.player.room.name
                        self.player.room.name = args[0]
                        if old_name in self.manager.rooms:
                            self.manager.rooms[args[0]] = self.manager.rooms.pop(
                                old_name
                            )
                        self.player.append_sign(
                            Sign("info", f"Room renamed to {args[0]}", "set_room_name")
                        )
                elif op_type == "random":
                    self.player.append_sign(Sign("info", random.random(), "random"))
                elif op_type == "get_room":
                    self.player.append_sign(
                        Sign("info", list(self.manager.rooms.keys()), f"{op_type}_{i}")
                    )
                elif op_type == "get_dashboard":
                    rooms_data = self.manager.get_dashboard_data()
                    self.player.append_sign(
                        Sign("info", rooms_data, f"{op_type}_{i}")
                    )
                elif op_type == "create_room":
                    room = self.manager.create_room(args[0] if args else "")
                    self.manager.join_room(self.player, room.name)
                    self.player.room.rights[self.player.client_id] = Rights.OWNER
                    self.player.append_sign(Sign("info", room.name, f"{op_type}_{i}"))
                elif op_type == "deal_cards":
                    if self.player.room is None:
                        self.player.append_sign(
                            Sign("error", "Not in a room.", "deal_cards")
                        )
                    elif not args:
                        self.player.append_sign(
                            Sign("error", "No cards provided.", "deal_cards")
                        )
                    else:
                        if args[0] == "random":
                            rest = args[1:]
                            if "--" in rest:
                                split_idx = rest.index("--")
                                player_names = rest[:split_idx]
                                roles = rest[split_idx + 1:]
                            else:
                                player_names = [
                                    p.name for p in self.player.room.players
                                ]
                                roles = rest
                            if len(roles) != len(player_names):
                                n_players = len(player_names)
                                self.player.append_sign(
                                    Sign(
                                        "error",
                                        f"Need {n_players} roles, got {len(roles)}.",
                                        "deal_cards",
                                    )
                                )
                            else:
                                random.shuffle(roles)
                                cards = dict(
                                    zip(player_names, roles, strict=False)
                                )
                                self.player.room.roles.update(cards)
                                assigned = ", ".join(
                                    f"{k}->{v}" for k, v in cards.items()
                                )
                                self.player.append_sign(
                                    Sign(
                                        "info",
                                        f"Cards dealt: {assigned}",
                                        "deal_cards",
                                    )
                                )
                                for player in self.player.room.players:
                                    if player.name in cards:
                                        msg = GetCardMessage(
                                            player, role=cards[player.name]
                                        )
                                        player.append_sign(
                                            Sign("message", msg, "deal_cards")
                                        )
                        else:
                            if len(args) == 1:
                                try:
                                    cards = json.loads(args[0])
                                except json.JSONDecodeError:
                                    cards = None
                            else:
                                cards = {}
                                for j in range(0, len(args), 2):
                                    cards[args[j]] = args[j + 1]
                            if not isinstance(cards, dict):
                                self.player.append_sign(
                                    Sign("error", "Invalid card format.", "deal_cards")
                                )
                            else:
                                self.player.room.roles.update(cards)
                                assigned = ", ".join(
                                    f"{k}->{v}" for k, v in cards.items()
                                )
                                self.player.append_sign(
                                    Sign(
                                        "info",
                                        f"Cards dealt: {assigned}",
                                        "deal_cards",
                                    )
                                )
                                for player in self.player.room.players:
                                    if player.name in cards:
                                        msg = GetCardMessage(
                                            player, role=cards[player.name]
                                        )
                                        player.append_sign(
                                            Sign("message", msg, "deal_cards")
                                        )
                else:
                    manager_logger.warning(
                        f"Operation {op_type} is not implemented in manager."
                    )
                    self.player.append_sign(
                        Sign(
                            "error",
                            f"Operation {op_type} is not implemented in manager.",
                            f"{op_type}_{i}",
                        ),
                    )
                continue

            method = getattr(self.player, op_type, None)
            if method is None or not callable(method):
                conn_logger.warning(f"Player has no callable attribute {op_type}.")
                results[f"{op_type}_{i}"] = Sign(
                    "error",
                    f"Player has no callable attribute {op_type}.",
                    f"{op_type}_{i}",
                )
                continue
            try:
                result = method(*args)
                sign = Sign("info", result, f"{op_type}_{i}")
                results[f"{op_type}_{i}"] = sign
            except Exception as e:
                conn_logger.error(
                    f"Error executing {op_type}_{i} with args {args}: {e}"
                )
                sign = Sign("error", str(e), f"{op_type}_{i}")
                results[f"{op_type}_{i}"] = sign

        if self.player.room is not None:
            thinking = data.get("thinking")
            if not isinstance(thinking, str):
                thinking = None
            self.player.room.add_record_input(
                player_name=self.player.name,
                operations=operations,
                thinking=thinking,
            )

        for sign in results:
            self.player.append_sign(results[sign])

    def append_sign(self, sign: Sign) -> None:
        data = json.dumps(
            {
                "time": sign.time.strftime(r"%Y-%m-%d %H:%M:%S"),
                "level": sign.level,
                "context": sign.context,
                "source": sign.source,
            },
            default=Manager.process_class,
            ensure_ascii=False,
        )
        if self.player.room is not None:
            self.player.room.add_record_output(self.player.name, sign)
        self.manager.send_message(self.sid, data)


class Manager:
    rooms: dict[str, Room] = {}  # room name -> Room
    players: dict[str, Player] = {}  # client_id -> Player
    connections: dict[str, Connection] = {}  # sid -> Connection

    def __init__(self) -> None:
        self.init_socketio()

    def init_socketio(self) -> None:
        self.sio = socketio.Server(cors_allowed_origins="*")
        static_dir = os.path.join(os.path.dirname(__file__), "static")
        static_files: dict[str, Any] = {
            "/": os.path.join(static_dir, "index.html"),
            "/assets": os.path.join(static_dir, "assets"),
        }
        self.app = socketio.WSGIApp(self.sio, static_files=static_files)

        @self.sio.event
        def connect(
            sid: str, environ: dict[str, Any], auth: dict[str, Any] | None
        ) -> None:
            manager_logger.info(f"Client connected: {sid=}{environ=}{auth=}")
            if auth is None:
                manager_logger.warning(
                    f"Client {sid} did not provide auth information."
                )
                self.sio.disconnect(sid)
                return
            client_id = auth.get("id")
            if not isinstance(client_id, str):
                manager_logger.warning(
                    f"Client {sid} provided invalid auth id: {client_id}"
                )
                self.sio.disconnect(sid)
                return
            for conn in self.connections.values():
                if conn.player.client_id == client_id:
                    manager_logger.warning(
                        f"Client {sid} attempted to connect with"
                        f" an already connected id: {client_id}"
                    )
                    self.sio.disconnect(sid)
                    return
            manager_logger.info(f"Client {sid} provided auth id: {client_id}")
            if client_id in self.players:
                manager_logger.info(
                    f"Client {sid} matched with existing player "
                    f"{self.players[client_id].name}."
                )
                self.connections[sid] = Connection(self.players[client_id], sid, self)
            else:
                manager_logger.info("adding new player")
                player = Player(
                    name=auth.get("name", f"Player-{client_id}"),
                    alias=auth.get("alias", ""),
                    client_id=client_id,
                )
                self.players[client_id] = player
                self.connections[sid] = Connection(player, sid, self)

        @self.sio.event
        def disconnect(sid: str) -> None:
            manager_logger.info(f"Client disconnected: {sid}")
            self.connections.pop(sid, None)

        @self.sio.event
        def message(sid: str, data: str) -> Any:
            manager_logger.info(f"Message received from {sid}: {data}")
            try:
                data_dict = json.loads(data) if isinstance(data, str) else data
            except json.JSONDecodeError:
                manager_logger.warning(f"Invalid JSON received from {sid}: {data}")
                self.sio.emit("error", "Invalid JSON format", to=sid)
                return

            conn = self.connections.get(sid)
            if conn is None:
                manager_logger.warning(f"No connection found for sid {sid}.")
                self.sio.emit("error", "No connection found for your session.", to=sid)
                return
            conn.handler(data_dict)

        @self.sio.event
        def dashboard(sid: str, data: Any = None) -> None:
            rooms_data = []
            for room in self.rooms.values():
                players_data = []
                for player in room.players:
                    rights = room.get_player_rights(player)
                    players_data.append({
                        "name": player.name,
                        "alias": player.alias,
                        "client_id": player.client_id,
                        "rights": rights.name,
                        "is_open_eyes": player.is_open_eyes,
                    })
                rooms_data.append({
                    "name": room.name,
                    "player_count": len(room.players),
                    "players": players_data,
                })
            self.sio.emit(
                "dashboard",
                json.dumps(rooms_data, ensure_ascii=False),
                to=sid,
            )

        @self.sio.event
        def error(sid: str, data: Any) -> None:
            manager_logger.error(f"Error from {sid}: {data}")

        self.server = pywsgi.WSGIServer((IP, PORT), self.app)

    def start(self) -> None:
        self.server.start()

    def create_room(self, name: str = "") -> Room:
        room = Room() if not name else Room(name)
        self.rooms[room.name] = room
        return room

    def get_room(self, name: str) -> Room | None:
        """
        获取房间
        """
        return self.rooms.get(name)

    def get_dashboard_data(self) -> list[dict[str, Any]]:
        rooms_data = []
        for room in self.rooms.values():
            players_data = []
            for player in room.players:
                rights = room.get_player_rights(player)
                players_data.append({
                    "name": player.name,
                    "alias": player.alias,
                    "client_id": player.client_id,
                    "rights": rights.name,
                    "is_open_eyes": player.is_open_eyes,
                })
            rooms_data.append({
                "name": room.name,
                "player_count": len(room.players),
                "players": players_data,
            })
        return rooms_data

    def get_all_rooms(self) -> list[Room]:
        """
        获取所有房间
        """
        return list(self.rooms.values())

    def remove_room(self, name: str) -> None:
        """
        移除房间
        """
        if name in self.rooms:
            room = self.rooms[name]
            for p in room.players:
                room.remove_player(p, "close_room")
            room.close_records()
            del self.rooms[name]
            manager_logger.info(f"Room removed: {name}, records saved")
        else:
            manager_logger.warning(f"Attempted to remove non-existent room: {name}")

    def join_room(self, player: Player, room_name: str) -> None:
        """
        玩家加入房间
        """
        room = self.get_room(room_name)
        if room is None:
            manager_logger.warning(f"Room {room_name} does not exist.")
            player.append_sign(
                Sign("error", f"Room {room_name} does not exist.", "join_room")
            )
            return
        room.add_player(player)
        player.append_sign(Sign("info", f"Joined room {room_name}.", "join_room"))

    def leave_room(self, player: Player) -> None:
        """
        玩家离开房间
        """
        if player.room is None:
            manager_logger.warning(f"Player {player.name} is not in any room.")
            player.append_sign(Sign("error", "You are not in any room.", "leave_room"))
            return
        room_name = player.room.name
        player.room.remove_player(player)
        player.append_sign(Sign("info", f"Left room {room_name}.", "leave_room"))

    @classmethod
    def process_class(cls, obj: Any) -> Any:
        """
        处理类对象
        """
        if isinstance(obj, Player):
            return {"type": "Player", "data": {"name": obj.name, "alias": obj.alias}}
        if isinstance(obj, Message):
            return obj.to_dict()
        raise TypeError(f"Object of type {obj.__class__.__name__}")

    def send_message(self, sid: str, message: str) -> None:
        """
        发送消息
        """
        self.sio.emit("message", message, to=sid)

    def close(self) -> None:
        """
        关闭服务器
        """
        self.server.stop()
        for room in list(self.rooms.values()):
            self.remove_room(room.name)
        manager_logger.info("Server stopped.")


class Room:
    players: list[Player]
    rights: dict[str, Rights]  # client_id -> Rights
    name: str

    def __init__(self, name: str | None = None) -> None:
        self.name = name if name is not None else f"Room-{uuid.uuid4().hex}"
        self.players = []
        self.rights = {}
        self.roles: dict[str, str] = {}
        self._record_file: IO[str] | None = None

    def add_message(self, message: Message) -> None:
        """
        添加消息
        """
        for player in self.players:
            if (
                MessageFeature.ONLY_OPEN_EYES in message.feature
                and not player.is_open_eyes
            ) or (message.player is player):
                continue
            player.append_sign(Sign("message", message, message.player))

    def add_player(self, player: Player, rights: Rights = Rights.COMMON) -> None:
        """
        添加玩家
        """
        if player.client_id is None:
            room_logger.error(f"player{player.name} does not have client")
            return
        self.players.append(player)
        self.add_message(AddPlayerMessage(player))
        player.room = self
        self.rights[player.client_id] = rights
        room_logger.info(f"Player added to room: {player.name} -> {self.name}")

    def remove_player(self, player: Player, reason: None | str = None) -> None:
        """
        移除玩家
        """
        if player not in self.players:
            room_logger.warning(
                f"Room {self.name} does not contain player {player.name}."
            )
            return
        self.players.remove(player)
        player.room = None
        room_logger.info(f"Player removed from room: {player.name} -> {self.name}")
        self.add_message(RemovePlayerMessage(player, reason=reason))

    def get_player_rights(self, player: Player) -> Rights:
        """
        获取玩家权限
        """
        if player.client_id is None:
            room_logger.error(f"player{player.name} does not have client")
            return Rights.COMMON
        return self.rights.get(player.client_id, Rights.COMMON)

    def change_player_rights(self, player: Player, rights: Rights) -> None:
        """
        修改玩家权限
        """
        if player.client_id is None:
            room_logger.error(f"player{player.name} does not have client")
            return
        self.rights[player.client_id] = rights

    def add_record_input(
        self,
        player_name: str,
        operations: list[Any],
        thinking: str | None,
    ) -> None:
        if self._record_file is None:
            os.makedirs(RECORDS_DIR, exist_ok=True)
            timestamp = datetime.now().strftime(r"%Y%m%d_%H%M%S")
            filename = f"{self.name}_{timestamp}.jsonl"
            self._record_file = open(  # noqa: SIM115
                os.path.join(RECORDS_DIR, filename),
                "a",
                encoding="utf-8",
            )
        record = [
            player_name,
            "input",
            {
                "time": datetime.now().isoformat(),
                "operations": operations,
                "thinking": thinking,
            },
        ]
        self._record_file.write(
            json.dumps(record, ensure_ascii=False, default=str) + "\n"
        )
        self._record_file.flush()

    def add_record_output(
        self,
        player_name: str,
        sign: Sign,
    ) -> None:
        if self._record_file is None:
            os.makedirs(RECORDS_DIR, exist_ok=True)
            timestamp = datetime.now().strftime(r"%Y%m%d_%H%M%S")
            filename = f"{self.name}_{timestamp}.jsonl"
            self._record_file = open(  # noqa: SIM115
                os.path.join(RECORDS_DIR, filename),
                "a",
                encoding="utf-8",
            )
        record = [
            player_name,
            "output",
            {
                "time": sign.time.isoformat(),
                "level": sign.level,
                "context": sign.context,
                "source": sign.source,
            },
        ]
        self._record_file.write(
            json.dumps(record, ensure_ascii=False, default=Manager.process_class) + "\n"
        )
        self._record_file.flush()

    def close_records(self) -> None:
        if self._record_file is not None:
            self._record_file.close()
            self._record_file = None


class Player:
    is_open_eyes: bool = True
    name: str
    alias: str
    room: Room | None

    def __init__(
        self, name: str = "", alias: str = "", client_id: str | None = None
    ) -> None:
        self.name: str = name
        self.alias: str = alias
        self.client_id: str | None = client_id
        self.sign: list[Sign] = []
        self.room: Room | None = None
        self.append_sign: Callable[[Sign], None] = lambda sign: self.sign.append(sign)

    def open_eyes(self) -> list[Player]:
        """
        睁眼
        """
        if not self.room:
            self.append_sign(Sign("warning", "不在房间中，无法睁开眼睛", "open_eyes"))
            return []
        if self.is_open_eyes:
            self.append_sign(Sign("warning", "已经睁开眼睛了", "open_eyes"))
        else:
            self.is_open_eyes = True
            self.room.add_message(OpenEyesMessage(self))
        return [p for p in self.room.players if p.is_open_eyes and p is not self]

    def close_eyes(self) -> None:
        """
        闭眼
        """
        if not self.room:
            self.append_sign(Sign("warning", "不在房间中，无法闭上眼睛", "close_eyes"))
            return
        if not self.is_open_eyes:
            self.append_sign(Sign("warning", "已经闭上眼睛了", "close_eyes"))
        else:
            self.is_open_eyes = False
            self.room.add_message(CloseEyesMessage(self))

    def speak(self, context: str) -> None:
        """
        说话
        """
        if not self.room:
            self.append_sign(Sign("warning", "不在房间中，无法说话", "speak"))
            return
        self.room.add_message(SpeakMessage(self, context=context))
        return

    def gesture(self, context: str) -> None:
        """
        手势
        """
        if not self.room:
            self.append_sign(Sign("warning", "不在房间中，无法做手势", "gesture"))
            return
        self.room.add_message(GestureMessage(self, context=context))
        return

    def get_my_role(self) -> str | None:
        """
        获取自己的角色
        """
        if not self.room:
            return None
        return self.room.roles.get(self.name)

    def status(self) -> dict[str, str | None]:
        """
        获取玩家状态
        """
        room_name = self.room.name if self.room else None
        rights_name = (
            self.room.get_player_rights(self).name
            if self.room
            else Rights.BYSTANDER.name
        )
        return {
            "name": self.name,
            "alias": self.alias,
            "room": room_name,
            "rights": rights_name,
        }


def main() -> None:
    manager = Manager()
    try:
        logger.info("start server")
        manager.start()
        print("crtl+c end")
        gevent.wait()
    except KeyboardInterrupt:
        manager.close()
        print("end")


if __name__ == "__main__":
    main()
