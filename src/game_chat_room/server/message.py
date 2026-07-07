from __future__ import annotations

from dataclasses import dataclass, field
from enum import Enum, auto
from typing import TYPE_CHECKING, Any

if TYPE_CHECKING:
    from .main import Player


class MessageFeature(Enum):
    ONLY_OPEN_EYES = auto()


@dataclass
class Message:
    player: Player
    feature: tuple[MessageFeature, ...] = tuple()

    def to_dict(self) -> dict[str, Any]:
        return {
            "type": "Message",
            "data": {
                "type": self.__class__.__name__,
                "data": {
                    k: getattr(self, k)
                    for k in dir(self)
                    if not k.startswith("_")
                    and not callable(getattr(self, k))
                    and k != "to_dict"
                    and k != "feature"
                },
            },
        }


@dataclass
class SpeakMessage(Message):
    context: str = ""


@dataclass
class GestureMessage(Message):
    context: str = ""
    feature: tuple[MessageFeature, ...] = field(
        default=(MessageFeature.ONLY_OPEN_EYES,)
    )


@dataclass
class OpenEyesMessage(Message):
    feature: tuple[MessageFeature, ...] = field(
        default=(MessageFeature.ONLY_OPEN_EYES,)
    )


@dataclass
class CloseEyesMessage(Message):
    feature: tuple[MessageFeature, ...] = field(
        default=(MessageFeature.ONLY_OPEN_EYES,)
    )


@dataclass
class AddPlayerMessage(Message): ...


@dataclass
class RemovePlayerMessage(Message):
    reason: str | None = ""


@dataclass
class GetCardMessage(Message):
    role: str = ""


__all__ = [
    "Message",
    "SpeakMessage",
    "GestureMessage",
    "OpenEyesMessage",
    "CloseEyesMessage",
    "AddPlayerMessage",
    "RemovePlayerMessage",
    "GetCardMessage",
    "MessageFeature",
]
