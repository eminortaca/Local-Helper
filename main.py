"""
Jarvis Masaüstü Asistanı — Aşama 1 Terminal (CLI) Arayüzü.

Kullanım:
  python main.py                  # Etkileşimli sohbet modu
  python main.py --once "komut"   # Tek komut çalıştırıp çıkma modu
"""

from __future__ import annotations

import argparse
import sys
from typing import Any

from rich.console import Console
from rich.panel import Panel
from rich.table import Table
from rich.text import Text

from agent import JarvisAgent
from config import LOG_FILE, MODEL_NAME
from safety import requires_confirmation
from tools import TOOL_SCHEMAS

console = Console()


def show_banner(model_name: str) -> None:
    """Açılış karşılama panelini gösterir."""
    body = Text()
    body.append("Jarvis — Yerel Masaüstü Asistanı (Aşama 1)\n", style="bold cyan")
    body.append(f"Model: {model_name} (Ollama)  |  ", style="dim")
    body.append("Komutlar: /araclar, /temizle, /yardim, /cikis", style="dim")
    console.print(Panel(body, border_style="cyan", expand=False))


def show_tools() -> None:
    """Jarvis'in kullanabildiği tüm araçları tablo halinde listeler."""
    table = Table(title="Jarvis Yetenekleri (Araçlar)", border_style="blue")
    table.add_column("Araç", style="bold cyan")
    table.add_column("Açıklama", style="white")
    table.add_column("Onay?", justify="center", style="yellow")

    for schema in TOOL_SCHEMAS:
        fn = schema["function"]
        name = fn["name"]
        desc = fn["description"]
        needs_confirm = "Evet" if requires_confirmation(name) else "Hayır"
        table.add_row(name, desc, needs_confirm)

    console.print(table)


def show_help() -> None:
    """Örnek komutlar ve kullanım ipuçlarını gösterir."""
    help_text = (
        "[bold]Örnek Komutlar:[/bold]\n"
        "  • Masaüstündeki dosyaları listele\n"
        "  • Hesap makinesini aç\n"
        "  • YouTube'u aç\n"
        "  • İndirilenler klasöründe pdf ara\n"
        "  • Masaüstündeki not.txt dosyasını Belgelere taşı\n"
        "  • Alışveriş listesi diye bir not kaydet: süt, ekmek, yumurta\n"
        "  • Bilgisayarın disk durumu ve saat kaç?\n\n"
        "[bold]Özel Komutlar:[/bold]\n"
        "  /araclar  -> Kullanılabilir araçları listeler\n"
        "  /temizle  -> Sohbet hafızasını sıfırlar\n"
        "  /yardim   -> Bu yardım ekranını gösterir\n"
        "  /cikis    -> Programdan çıkar\n\n"
        f"[dim]İşlem kayıtları (log): {LOG_FILE}[/dim]"
    )
    console.print(Panel(help_text, title="Yardım", border_style="green"))


def cli_confirm(tool_name: str, _args: dict[str, Any], prompt_text: str) -> bool:
    """Riskli işlemlerden önce terminalde kullanıcıdan [E/h] onayı alır."""
    console.print(f"\n[bold yellow][ONAY GEREKLİ][/bold yellow] {prompt_text}")
    try:
        answer = console.input("[yellow]Bu işlemi onaylıyor musun? (e/H): [/yellow]").strip().lower()
    except (EOFError, KeyboardInterrupt):
        return False
    return answer in {"e", "evet", "y", "yes"}


def cli_tool_event(tool_name: str, args: dict[str, Any], status: str, result: str) -> None:
    """Araç çalıştığında terminalde şeffaf bir özet satırı gösterir."""
    color_map = {
        "ok": "green",
        "cancelled": "yellow",
        "blocked": "red",
        "error": "red",
    }
    color = color_map.get(status, "cyan")
    args_preview = ", ".join(f"{k}={v!r}" for k, v in args.items())
    first_line = result.splitlines()[0] if result else ""
    console.print(f"  [dim]⚙ {tool_name}({args_preview})[/dim] -> [{color}]{first_line}[/{color}]")


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Jarvis — Yerel Masaüstü Asistanı")
    parser.add_argument("--model", default=MODEL_NAME, help=f"Ollama model adı (varsayılan: {MODEL_NAME})")
    parser.add_argument("--once", default=None, help="Tek bir komut çalıştır ve çık")
    parser.add_argument("--yes", action="store_true", help="Onay isteyen araçları sormadan onayla (test amaçlı)")
    return parser.parse_args()


def main() -> int:
    args = parse_args()
    agent = JarvisAgent(model=args.model)

    ok, status_msg = agent.check_connection()
    if not ok:
        console.print(f"[bold red]Bağlantı Hatası:[/bold red] {status_msg}")
        return 1

    confirm_fn = (lambda *_a: True) if args.yes else cli_confirm

    # Tek komut modu
    if args.once:
        with console.status("[cyan]Jarvis düşünüyor...[/cyan]", spinner="dots"):
            reply = agent.handle_message(
                args.once,
                confirm_callback=confirm_fn,
                on_tool_event=cli_tool_event,
            )
        console.print(f"[bold cyan]Jarvis:[/bold cyan] {reply}")
        return 0

    # Etkileşimli mod
    show_banner(args.model)
    console.print("[dim]Başlamak için bir komut yaz (yardım için /yardim).[/dim]\n")

    while True:
        try:
            user_input = console.input("[bold green]Sen:[/bold green] ").strip()
        except (EOFError, KeyboardInterrupt):
            console.print("\n[cyan]Jarvis:[/cyan] Görüşmek üzere!")
            break

        if not user_input:
            continue

        lowered = user_input.lower()
        if lowered in {"/cikis", "/çıkış", "/exit", "/quit", "çıkış", "cikis"}:
            console.print("[cyan]Jarvis:[/cyan] Görüşmek üzere!")
            break
        if lowered in {"/araclar", "/araçlar", "/tools"}:
            show_tools()
            continue
        if lowered in {"/yardim", "/yardım", "/help"}:
            show_help()
            continue
        if lowered in {"/temizle", "/clear", "/reset"}:
            agent.reset_history()
            console.print("[dim]Sohbet geçmişi temizlendi.[/dim]")
            continue

        try:
            reply = agent.handle_message(
                user_input,
                confirm_callback=confirm_fn,
                on_tool_event=cli_tool_event,
            )
            console.print(f"[bold cyan]Jarvis:[/bold cyan] {reply}\n")
        except Exception as exc:  # noqa: BLE001
            console.print(f"[bold red]Hata:[/bold red] {exc}\n")

    return 0


if __name__ == "__main__":
    sys.exit(main())
