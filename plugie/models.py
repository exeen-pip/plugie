from __future__ import annotations

import hashlib
from dataclasses import asdict, dataclass, fields


@dataclass(slots=True)
class Track:
    title: str = ""
    artist: str = ""
    album: str = ""
    genre: str = ""
    year: str = ""
    artwork: str = ""
    preview: str = ""
    duration: int = 0
    rank: int = 0
    source_id: str = ""
    collection_id: str = ""
    source: str = ""

    @property
    def key(self) -> str:
        raw = f"{self.artist.lower().strip()}|{self.title.lower().strip()}"
        return hashlib.sha1(raw.encode()).hexdigest()[:12]

    @property
    def label(self) -> str:
        return f"{self.artist} — {self.title}" if self.artist else self.title

    def to_dict(self) -> dict:
        return asdict(self)

    @classmethod
    def from_dict(cls, data: dict) -> "Track":
        names = {f.name for f in fields(cls)}
        return cls(**{k: v for k, v in data.items() if k in names})

    def thumbnail_small(self) -> str:
        if "itunes.apple.com" in self.artwork or "mzstatic.com" in self.artwork:
            return self.artwork.replace("600x600", "320x320")
        return self.artwork
