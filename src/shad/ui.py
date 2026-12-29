"""Shared SHAD terminal palette and presentation helpers."""

import questionary
from rich.console import Console
from rich.panel import Panel
from rich.text import Text

console = Console()
STYLE = questionary.Style(
    [
        ("qmark", "fg:#a78bfa bold"),
        ("question", "bold"),
        ("answer", "fg:#c4b5fd bold"),
        ("pointer", "fg:#a78bfa bold"),
        ("highlighted", "fg:#ddd6fe bold"),
        ("selected", "fg:#c4b5fd"),
        ("instruction", "fg:#8b8b9a italic"),
        ("text", "fg:#f4f4f5"),
        ("disabled", "fg:#777783 italic"),
    ]
)


def show_header() -> None:
    title = Text.assemble(
        ("SHAD", "bold #c4b5fd"),
        ("  ·  personal command center", "dim"),
    )
    console.print()
    console.print(Panel.fit(title, border_style="#8b5cf6", padding=(0, 2)))
