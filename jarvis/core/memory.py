"""
Jarvis 2. Beyin — SQLite Kalıcı Hafıza Modülü.

Kullanıcı hakkında öğrenilen bilgileri (profil, hedefler, motivasyon notları, tercihler)
`jarvis_memory.db` veritabanında kalıcı olarak saklar ve her konuşmada beyne sunar.
"""

from __future__ import annotations

import sqlite3
from contextlib import closing
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path

from jarvis.config import MEMORY_DB_FILE, normalize_turkish_key

VALID_CATEGORIES: tuple[str, ...] = (
    "profil",
    "hedef",
    "tercih",
    "motivasyon",
    "not",
    "genel",
)


@dataclass
class MemoryItem:
    """Veritabanındaki tek bir kalıcı hafıza kaydı."""

    id: int
    category: str
    content: str
    created_at: str
    updated_at: str


class MemoryStore:
    """SQLite üzerinde kişisel hafıza kayıtlarını yöneten depo sınıfı."""

    def __init__(self, db_path: Path = MEMORY_DB_FILE) -> None:
        self.db_path = db_path
        self._init_db()

    def _connect(self) -> sqlite3.Connection:
        conn = sqlite3.connect(str(self.db_path))
        conn.row_factory = sqlite3.Row
        return conn

    def _init_db(self) -> None:
        with closing(self._connect()) as conn:
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS memories (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    category TEXT NOT NULL DEFAULT 'genel',
                    content TEXT NOT NULL,
                    created_at TEXT NOT NULL,
                    updated_at TEXT NOT NULL
                )
                """
            )
            conn.commit()

    @staticmethod
    def _clean_category(category: str) -> str:
        key = normalize_turkish_key(category or "genel")
        return key if key in VALID_CATEGORIES else "genel"

    @staticmethod
    def _row_to_item(row: sqlite3.Row) -> MemoryItem:
        return MemoryItem(
            id=int(row["id"]),
            category=str(row["category"]),
            content=str(row["content"]),
            created_at=str(row["created_at"]),
            updated_at=str(row["updated_at"]),
        )

    def add(self, content: str, category: str = "genel") -> tuple[MemoryItem, bool]:
        """Yeni bir kalıcı hafıza ekler; aynı bilgi zaten varsa tekrar eklemez."""
        cleaned_content = " ".join(content.strip().split())
        if not cleaned_content:
            raise ValueError("Hafıza içeriği boş olamaz.")

        cleaned_category = self._clean_category(category)
        normalized_new = normalize_turkish_key(cleaned_content)
        now = datetime.now().isoformat(timespec="seconds")

        for existing in self.list_all(limit=200):
            if normalize_turkish_key(existing.content) == normalized_new:
                return existing, False

        with closing(self._connect()) as conn:
            cursor = conn.execute(
                """
                INSERT INTO memories (category, content, created_at, updated_at)
                VALUES (?, ?, ?, ?)
                """,
                (cleaned_category, cleaned_content, now, now),
            )
            new_id = int(cursor.lastrowid)
            conn.commit()

        return MemoryItem(new_id, cleaned_category, cleaned_content, now, now), True

    def list_all(self, limit: int = 50) -> list[MemoryItem]:
        """En güncelden eskiye doğru hafıza kayıtlarını döner."""
        with closing(self._connect()) as conn:
            rows = conn.execute(
                """
                SELECT id, category, content, created_at, updated_at
                FROM memories
                ORDER BY id DESC
                LIMIT ?
                """,
                (limit,),
            ).fetchall()
        return [self._row_to_item(r) for r in rows]

    def search(self, query: str, limit: int = 15) -> list[MemoryItem]:
        """Türkçe harf duyarsız olarak içerik ve kategori içinde arama yapar."""
        cleaned = query.strip()
        if not cleaned:
            return self.list_all(limit=limit)

        tokens = [normalize_turkish_key(tok) for tok in cleaned.split() if tok.strip()]
        all_items = self.list_all(limit=300)

        scored: list[tuple[int, MemoryItem]] = []
        for item in all_items:
            haystack = normalize_turkish_key(f"{item.category} {item.content}")
            hits = sum(1 for tok in tokens if tok in haystack)
            if hits > 0:
                scored.append((hits, item))

        scored.sort(key=lambda pair: (pair[0], pair[1].id), reverse=True)
        return [item for _, item in scored[:limit]]

    def delete_by_id(self, memory_id: int) -> bool:
        """ID'si verilen hafıza kaydını siler."""
        with closing(self._connect()) as conn:
            cursor = conn.execute("DELETE FROM memories WHERE id = ?", (memory_id,))
            conn.commit()
            return cursor.rowcount > 0

    def delete_matching(self, query: str) -> list[MemoryItem]:
        """ID (#3 veya 3) ya da anahtar kelimeyle eşleşen kayıtları siler."""
        cleaned = query.strip().lstrip("#")
        if cleaned.isdigit():
            target_id = int(cleaned)
            existing = [m for m in self.list_all(limit=300) if m.id == target_id]
            if existing and self.delete_by_id(target_id):
                return existing
            return []

        matches = self.search(cleaned, limit=5)
        deleted: list[MemoryItem] = []
        for item in matches:
            if self.delete_by_id(item.id):
                deleted.append(item)
        return deleted

    def clear_all(self) -> int:
        """Tüm hafıza kayıtlarını temizler ve silinen sayıyı döner."""
        with closing(self._connect()) as conn:
            cursor = conn.execute("DELETE FROM memories")
            conn.commit()
            return cursor.rowcount

    def format_for_prompt(self, limit: int = 15) -> str:
        """Sistem prompt'una eklenecek kısa hafıza özetini üretir."""
        items = self.list_all(limit=limit)
        if not items:
            return ""
        lines = ["Kullanıcı Hakkında Kalıcı Hafızan (bunları biliyorsun ve hatırla):"]
        for item in reversed(items):
            lines.append(f"- [#{item.id} | {item.category}] {item.content}")
        return "\n".join(lines)


memory_store = MemoryStore()
