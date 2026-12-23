"""
Tüm Jarvis araçlarını (files, system, memory_tools) tek bir yerde birleştirir.

Yeni bir yetenek eklemek için:
1. jarvis/tools/ altına yeni bir dosya yaz (veya uygun dosyaya fonksiyon + şema ekle).
2. Modülü aşağıdaki TOOL_MODULES listesine ekle — Jarvis onu otomatik tanır.
"""

from __future__ import annotations

from typing import Any, Callable

from jarvis.tools import files, memory_tools, system

TOOL_MODULES = (files, system, memory_tools)

TOOL_REGISTRY: dict[str, Callable[..., str]] = {}
TOOL_SCHEMAS: list[dict[str, Any]] = []

for _mod in TOOL_MODULES:
    TOOL_REGISTRY.update(_mod.TOOLS)
    TOOL_SCHEMAS.extend(_mod.SCHEMAS)
