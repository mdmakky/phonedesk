"""A phone notification as the side panel shows it."""
from dataclasses import dataclass


@dataclass(frozen=True)
class Note:
    id: str
    app: str
    title: str
    text: str
    icon_path: str
    dismissable: bool
    reply_id: str
