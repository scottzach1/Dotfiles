"""Checks that the settings can be read, and that the lists and links are in order."""

import json
import re
import subprocess
import sys
import tomllib
from pathlib import Path

errors = []
files = subprocess.check_output(["git", "ls-files", "-z"], text=True).split("\0")[:-1]

for name in files:
    path = Path(name)
    try:
        if path.suffix == ".toml":
            tomllib.loads(path.read_text())
        elif path.suffix in (".json", ".jsonc"):
            # Drop the comments, but not a // inside a string. Then the commas before a bracket.
            text = re.sub(
                r'("(?:\\.|[^"\\])*")|//[^\n]*',
                lambda m: m[1] or "",
                path.read_text(),
            )
            json.loads(re.sub(r",(\s*[}\]])", r"\1", text))
    except ValueError as error:
        errors.append(f"{name}: {error}")

seen = {}
for name in ("packages-pacman.lst", "packages-paru.lst", "packages-pacstrap.lst"):
    path = Path(name)
    names = path.read_text().split()
    if names != sorted(names):
        errors.append(f"{path}: not in alphabetical order")
    for package in names:
        # The first script needs some of the second script's packages.
        if package in seen and path.stem != "packages-pacstrap":
            errors.append(f"{path}: {package} is already in {seen[package]}")
        seen[package] = path
for package in re.sub(r"#.*", "", Path("packages-extra.lst").read_text()).split():
    if package in seen:
        errors.append(f"packages-extra.lst: {package} is already in {seen[package]}")

for link in re.findall(r"\]\((?!https?:|#)([^)]+)\)", Path("README.md").read_text()):
    if not Path(link).exists():
        errors.append(f"README.md: {link} does not exist")

print("\n".join(errors))
sys.exit(bool(errors))
