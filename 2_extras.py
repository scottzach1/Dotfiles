#!/usr/bin/env -S uv run --quiet --script
# /// script
# requires-python = ">=3.12"
# dependencies = ["textual>=6"]
# ///
"""Shows the optional programs in packages-extra.lst, and installs the ones you choose with paru."""

import os
import re
import subprocess
import sys
from dataclasses import dataclass
from pathlib import Path
from typing import ClassVar

from rich.text import Text
from textual.app import App, ComposeResult
from textual.binding import Binding
from textual.widgets import Footer, OptionList, Static
from textual.widgets.option_list import Option

CATALOGUE = Path(__file__).with_name("packages-extra.lst")


@dataclass
class Extra:
    group: str
    packages: list[str]
    description: str
    size: float  # GB
    installed: bool = False
    chosen: bool = False


def read(text: str, installed: set[str]) -> list[Extra]:
    extras, group = [], ""
    for line in text.splitlines():
        if line.startswith("## "):
            group = line[3:].strip()
        elif match := re.fullmatch(r"([^#]+)#\s*(.+), ([\d.]+) GB\s*", line):
            packages = match[1].split()
            extras.append(Extra(group, packages, match[2], float(match[3]), installed.issuperset(packages)))
        elif line.strip() and not line.startswith("#"):
            sys.exit(f"{CATALOGUE.name}: cannot read this line: {line}")
    return extras


class Extras(App[list[str]]):
    ENABLE_COMMAND_PALETTE = False
    CSS = """
    OptionList { height: 1fr; border: none; padding: 1 2; }
    #total { padding: 0 2; color: $text-muted; }
    """
    BINDINGS: ClassVar = [
        Binding("space", "toggle", "Choose", priority=True),
        Binding("a", "all", "All or none"),
        Binding("i", "install", "Install"),
        Binding("q,escape", "quit", "Quit"),
    ]

    def __init__(self, extras: list[Extra]) -> None:
        super().__init__()
        self.extras = extras

    def compose(self) -> ComposeResult:
        options, group = [], None
        for index, extra in enumerate(self.extras):
            if extra.group != group:
                options += [None] * (group is not None)
                options.append(Option(Text(extra.group, "bold"), disabled=True))
                group = extra.group
            options.append(Option(self.row(extra), id=str(index), disabled=extra.installed))
        yield OptionList(*options)
        yield Static(id="total")
        yield Footer()

    def on_mount(self) -> None:
        self.update()

    def row(self, extra: Extra) -> Text:
        mark = "✓" if extra.installed else "x" if extra.chosen else " "
        size = "installed" if extra.installed else f"{extra.size:.1f} GB"
        return Text(f"[{mark}] {extra.packages[0]:<24}{extra.description:<34}{size:>9}")

    def update(self) -> None:
        for index, extra in enumerate(self.extras):
            self.query_one(OptionList).replace_option_prompt(str(index), self.row(extra))
        chosen = [extra for extra in self.extras if extra.chosen]
        total = sum(extra.size for extra in chosen)
        self.query_one("#total", Static).update(f"{len(chosen)} chosen, about {total:.1f} GB")

    def action_toggle(self) -> None:
        option = self.query_one(OptionList).highlighted_option
        if option and option.id:
            extra = self.extras[int(option.id)]
            extra.chosen = not extra.chosen
            self.update()

    def on_option_list_option_selected(self) -> None:
        self.action_toggle()

    def action_all(self) -> None:
        free = [extra for extra in self.extras if not extra.installed]
        chosen = not all(extra.chosen for extra in free)
        for extra in free:
            extra.chosen = chosen
        self.update()

    def action_install(self) -> None:
        self.exit([name for extra in self.extras if extra.chosen for name in extra.packages])


def main() -> None:
    installed = set(subprocess.run(["pacman", "-Qq"], capture_output=True, text=True, check=True).stdout.split())
    names = Extras(read(CATALOGUE.read_text(), installed)).run()
    if names:
        print("paru -S --needed", *names, flush=True)
        os.execvp("paru", ["paru", "-S", "--needed", *names])
    print("Nothing to install")


if __name__ == "__main__":
    main()
