#!/usr/bin/env -S uv run --quiet --script
# /// script
# requires-python = ">=3.12"
# dependencies = ["textual>=6"]
# ///
"""Presses the keys of 2_extras.py and checks what it would install. Usage: dev/test/extras.py"""

import asyncio
import importlib.util
import sys
from pathlib import Path

path = Path(__file__).parents[2] / "2_extras.py"
spec = importlib.util.spec_from_file_location("extras", path)
extras = sys.modules["extras"] = importlib.util.module_from_spec(spec)
spec.loader.exec_module(extras)

LIST = """
## First
one         # A program, 1.0 GB
two two-jre # Another, 2.5 GB
## Second
three       # Already there, 0.1 GB
four        # The last, 4.0 GB
"""


async def press(*keys: str) -> list[str] | None:
    app = extras.Extras(extras.read(LIST, {"three"}))
    async with app.run_test() as pilot:
        await pilot.press(*keys)
    return app.return_value


async def main() -> None:
    assert await press("i") == []
    assert await press("space", "q") is None
    assert await press("down", "space", "i") == ["two", "two-jre"]
    # It skips titles and what is installed.
    assert await press("down", "down", "enter", "i") == ["four"]
    assert await press("space", "space", "i") == []
    assert await press("a", "i") == ["one", "two", "two-jre", "four"]
    assert await press("a", "a", "i") == []
    # The real list can be read, and names nothing twice.
    names = [name for extra in extras.read(extras.CATALOGUE.read_text(), set()) for name in extra.packages]
    assert names and len(names) == len(set(names))


asyncio.run(main())
print("ok    2_extras.py")
