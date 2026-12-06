"""The scenarios in a feature file, as Mainline gives it."""

from dataclasses import dataclass


@dataclass(frozen=True)
class Scenario:
    name: str
    text: str


def scenarios_in(feature):
    found = []
    name, lines = None, []
    for line in feature.splitlines():
        stripped = line.strip()
        if stripped.startswith("Scenario:"):
            if name is not None:
                found.append(Scenario(name, "\n".join(lines).strip()))
            name, lines = stripped.removeprefix("Scenario:").strip(), [line]
        elif name is not None:
            lines.append(line)
    if name is not None:
        found.append(Scenario(name, "\n".join(lines).strip()))
    return found
