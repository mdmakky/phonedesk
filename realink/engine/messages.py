"""SMS records shared by the phone link and the Messages page."""
import re
from dataclasses import dataclass

from .bus import EngineError


@dataclass(frozen=True)
class Attachment:
    part: int
    mime: str
    thumbnail: str  # base64, may be empty
    uid: str


@dataclass(frozen=True)
class Message:
    thread: int
    uid: int
    body: str
    numbers: tuple
    date: int  # milliseconds since the epoch
    incoming: bool
    read: bool
    attachments: tuple = ()


def clean_number(number):
    number = re.sub(r"[\s\-()]", "", number)
    if not re.fullmatch(r"\+?[0-9*#]+", number):
        raise EngineError("Enter a phone number")
    return number


def is_new_sms(message, since, seen):
    """True once for each unread incoming message that arrived after `since` (ms)."""
    if not message.incoming or message.read or message.date <= since or message.uid in seen:
        return False
    seen.add(message.uid)
    return True
