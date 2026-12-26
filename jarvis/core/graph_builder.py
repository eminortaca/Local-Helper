"""
2. Beyin Graf Oluşturucu ve Obsidian (.md) Dışa Aktarıcı.

SQLite hafızasındaki kayıtları:
1. Etkileşimli ağ grafiği (düğümler + otomatik konu bağlantıları) haline getirir.
2. İstenirse gerçek Obsidian'da açılabilecek `[[wiki-link]]` bağlantılı Markdown
   notlarına (`obsidian_vault/`) aktarır.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from pathlib import Path

from jarvis.config import PROJECT_DIR, normalize_turkish_key
from jarvis.core.memory import MemoryItem, MemoryStore

DEFAULT_VAULT_DIR = PROJECT_DIR / "obsidian_vault"

# Kategori renk paleti (Obsidian koyu temasıyla uyumlu neon tonlar)
CATEGORY_COLORS: dict[str, str] = {
    "profil": "#38bdf8",      # camgöbeği
    "hedef": "#4ade80",       # zümrüt yeşili
    "motivasyon": "#c084fc",  # mor
    "tercih": "#fbbf24",      # kehribar
    "not": "#fb7185",         # mercan pembe
    "genel": "#94a3b8",       # gümüş gri
}

# Otomatik konu bağlantısı çıkarırken yok sayılacak yaygın Türkçe dolgu kelimeleri
TURKISH_STOPWORDS: set[str] = {
    "acaba", "ama", "ancak", "artık", "aslında", "az", "bana", "bazen", "bazı",
    "belki", "ben", "beni", "benim", "beri", "bile", "bir", "biraz", "birçok",
    "biri", "birkaç", "birşey", "biz", "bize", "bizi", "bizim", "bu", "buna",
    "bunda", "bundan", "bunu", "bunun", "burada", "çok", "çünkü", "da", "daha",
    "dahi", "de", "defa", "değil", "diye", "diğer", "dokuz", "dolayı", "dört",
    "eğer", "en", "et", "etti", "fakat", "gibi", "göre", "halen", "hangi",
    "hatta", "hem", "henüz", "hep", "hepsi", "her", "herkes", "hiç", "için",
    "iki", "ile", "ilgili", "ise", "işte", "kadar", "karşı", "kendi", "kendine",
    "ki", "kim", "kime", "kimi", "kullanıcı", "kullanıcının", "mı", "mi", "mu",
    "mü", "nasıl", "ne", "neden", "nerde", "nerede", "nereye", "niçin", "niye",
    "o", "olan", "olarak", "oldu", "olduğu", "olmak", "olsa", "olsun", "olur",
    "on", "ona", "ondan", "onlar", "onu", "onun", "orada", "oysa", "öyle",
    "pek", "rağmen", "sadece", "sanki", "sen", "senden", "seni", "senin",
    "siz", "size", "sizi", "sizin", "sonra", "şu", "şuna", "şunu", "tabii",
    "tam", "tüm", "üç", "üzere", "var", "ve", "veya", "ya", "yani", "yapıyor",
    "yapmak", "yeni", "yerine", "yine", "yok", "zaman", "zaten",
}


@dataclass
class GraphNode:
    """Graf üzerindeki tek bir düğüm (merkez, kategori veya hafıza kaydı)."""

    node_id: str
    label: str
    node_type: str  # "hub" | "category" | "memory"
    category: str
    color: str
    full_text: str = ""
    created_at: str = ""
    memory_id: int | None = None
    keywords: list[str] = field(default_factory=list)


@dataclass
class GraphEdge:
    """İki düğüm arasındaki bağlantı (kategori bağı veya ortak konu bağı)."""

    source: str
    target: str
    edge_type: str  # "hierarchy" | "topic"
    label: str = ""


@dataclass
class BrainGraphData:
    """Görselleştirilmeye hazır tüm düğüm ve kenar listesi."""

    nodes: list[GraphNode]
    edges: list[GraphEdge]


def extract_keywords(text: str) -> list[str]:
    """Metinden Türkçe dolgu kelimelerini eleyerek anlamlı konu kelimelerini çıkarır."""
    normalized = normalize_turkish_key(text)
    words = re.findall(r"[a-zçğıöşü0-9]+", normalized)
    keywords: list[str] = []
    seen: set[str] = set()
    for word in words:
        if len(word) < 4 or word.isdigit() or word in TURKISH_STOPWORDS:
            continue
        # Basit kök yaklaşımı (ilk 6 karakter benzerliği yerine temiz kelime)
        if word not in seen:
            seen.add(word)
            keywords.append(word)
    return keywords


def _short_label(text: str, max_len: int = 26) -> str:
    cleaned = " ".join(text.split())
    if len(cleaned) <= max_len:
        return cleaned
    return cleaned[: max_len - 1].rstrip() + "…"


def build_brain_graph(store: MemoryStore, limit: int = 120) -> BrainGraphData:
    """SQLite hafızasından Obsidian benzeri düğüm ve bağlantı grafiğini oluşturur."""
    items = store.list_all(limit=limit)
    if not items:
        return BrainGraphData(nodes=[], edges=[])

    nodes: list[GraphNode] = []
    edges: list[GraphEdge] = []

    # Merkez çekirdek düğüm
    hub_id = "hub:jarvis"
    nodes.append(
        GraphNode(
            node_id=hub_id,
            label="2. Beyin",
            node_type="hub",
            category="genel",
            color="#e0f2fe",
            full_text=f"Jarvis 2. Beyin — Toplam {len(items)} kalıcı hafıza kaydı.",
        )
    )

    seen_categories: set[str] = set()
    memory_nodes: list[GraphNode] = []

    for item in items:
        cat = item.category or "genel"
        cat_id = f"cat:{cat}"
        cat_color = CATEGORY_COLORS.get(cat, "#94a3b8")

        if cat not in seen_categories:
            seen_categories.add(cat)
            nodes.append(
                GraphNode(
                    node_id=cat_id,
                    label=cat.capitalize(),
                    node_type="category",
                    category=cat,
                    color=cat_color,
                    full_text=f"'{cat}' kategorisindeki hafıza kayıtları.",
                )
            )
            edges.append(GraphEdge(source=hub_id, target=cat_id, edge_type="hierarchy"))

        kws = extract_keywords(item.content)
        mem_node = GraphNode(
            node_id=f"mem:{item.id}",
            label=_short_label(item.content),
            node_type="memory",
            category=cat,
            color=cat_color,
            full_text=item.content,
            created_at=item.created_at,
            memory_id=item.id,
            keywords=kws,
        )
        nodes.append(mem_node)
        memory_nodes.append(mem_node)
        edges.append(GraphEdge(source=cat_id, target=mem_node.node_id, edge_type="hierarchy"))

    # Ortak anlamlı kelime paylaşan hafızalar arasında çapraz konu bağlantısı kur
    for idx, left in enumerate(memory_nodes):
        if not left.keywords:
            continue
        left_set = set(left.keywords)
        for right in memory_nodes[idx + 1 :]:
            shared = sorted(left_set.intersection(right.keywords))
            if shared:
                edges.append(
                    GraphEdge(
                        source=left.node_id,
                        target=right.node_id,
                        edge_type="topic",
                        label=", ".join(shared[:2]),
                    )
                )

    return BrainGraphData(nodes=nodes, edges=edges)


def _safe_filename(text: str, fallback: str) -> str:
    cleaned = re.sub(r'[<>:"/\\|?*]+', "", text).strip()
    cleaned = re.sub(r"\s+", " ", cleaned)[:42].strip(" .")
    return cleaned or fallback


def export_to_obsidian_vault(store: MemoryStore, vault_dir: Path = DEFAULT_VAULT_DIR) -> tuple[Path, int]:
    """
    Tüm hafızayı gerçek Obsidian'da açılabilecek `[[wiki-link]]` bağlantılı
    Markdown (.md) notları olarak dışa aktarır.
    """
    vault_dir.mkdir(parents=True, exist_ok=True)
    items: list[MemoryItem] = store.list_all(limit=500)

    categories_dir = vault_dir / "Kategoriler"
    notes_dir = vault_dir / "Anilar"
    categories_dir.mkdir(exist_ok=True)
    notes_dir.mkdir(exist_ok=True)

    # Eski otomatik üretilen anı dosyalarını temizle ki silinen hafızalar kalmasın
    for old_md in notes_dir.glob("*.md"):
        old_md.unlink(missing_ok=True)

    cat_map: dict[str, list[str]] = {}
    kw_to_titles: dict[str, list[str]] = {}
    note_meta: list[tuple[MemoryItem, str, list[str]]] = []

    for item in items:
        title = f"#{item.id} - {_safe_filename(item.content, f'ani_{item.id}')}"
        kws = extract_keywords(item.content)[:5]
        note_meta.append((item, title, kws))
        cat_map.setdefault(item.category, []).append(title)
        for kw in kws:
            kw_to_titles.setdefault(kw, []).append(title)

    # Her anı için Obsidian Markdown dosyası yaz
    for item, title, kws in note_meta:
        related_titles: list[str] = []
        for kw in kws:
            for other in kw_to_titles.get(kw, []):
                if other != title and other not in related_titles:
                    related_titles.append(other)

        tags_yaml = ", ".join(f"#{k}" for k in kws) if kws else ""
        lines = [
            "---",
            f"id: {item.id}",
            f"category: {item.category}",
            f"created: {item.created_at}",
            "---",
            "",
            f"# {item.content}",
            "",
            f"**Kategori:** [[{item.category.capitalize()}]]",
        ]
        if tags_yaml:
            lines.append(f"**Konular:** {tags_yaml}")
        if related_titles:
            lines.append("")
            lines.append("## İlişkili Anılar")
            for rel in related_titles[:8]:
                lines.append(f"- [[{rel}]]")

        (notes_dir / f"{title}.md").write_text("\n".join(lines) + "\n", encoding="utf-8")

    # Kategori hub dosyaları
    for cat, titles in cat_map.items():
        cat_title = cat.capitalize()
        cat_lines = [
            f"# {cat_title}",
            "",
            "Bağlı olduğu merkez: [[2. Beyin Index]]",
            "",
            "## Kayıtlar",
            *(f"- [[{t}]]" for t in titles),
        ]
        (categories_dir / f"{cat_title}.md").write_text("\n".join(cat_lines) + "\n", encoding="utf-8")

    # Ana Index hub dosyası
    index_lines = [
        "# 2. Beyin Index",
        "",
        f"Jarvis tarafından dışa aktarılan toplam **{len(items)}** kalıcı hafıza kaydı.",
        "",
        "## Kategoriler",
        *(f"- [[{cat.capitalize()}]] ({len(titles)} kayıt)" for cat, titles in sorted(cat_map.items())),
    ]
    (vault_dir / "2. Beyin Index.md").write_text("\n".join(index_lines) + "\n", encoding="utf-8")

    return vault_dir, len(items)
