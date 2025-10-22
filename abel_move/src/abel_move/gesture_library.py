"""Utility classes for loading and accessing gesture definitions.

The original project stored joint values directly in :mod:`AbelGesture`.
This module exposes a small data access layer that keeps the joint database
separate from the behaviour code so that additional poses can be managed
without touching the control logic.
"""

from __future__ import annotations

import json
from dataclasses import dataclass
from importlib import resources
from typing import Dict, Iterator, List, Mapping, Optional

_GESTURE_RESOURCE = "gestures.json"


@dataclass(frozen=True)
class GestureDefinition:
    """Immutable description of a gesture.

    Parameters
    ----------
    name:
        Identifier used to retrieve the gesture.
    description:
        Human readable summary presented to users.
    positions:
        Target joint positions expressed in radians. The order matches
        :data:`abel_move.AbelMove.JOINT_NAMES`.
    velocities:
        Optional desired joint velocities.
    accelerations:
        Optional desired joint accelerations.
    sequence:
        Optional list of gesture names to perform sequentially.
    """

    name: str
    description: str
    positions: Optional[List[float]]
    velocities: Optional[List[float]] = None
    accelerations: Optional[List[float]] = None
    sequence: Optional[List[str]] = None

    def is_sequence(self) -> bool:
        """Return :data:`True` when the gesture is a named sequence."""

        return bool(self.sequence)


class GestureDatabase:
    """Accessor for the gesture definitions bundled with the package."""

    def __init__(self, gestures: Mapping[str, GestureDefinition]):
        self._gestures: Dict[str, GestureDefinition] = dict(gestures)

    @classmethod
    def from_default_resource(cls) -> "GestureDatabase":
        """Load gestures from the JSON file located in ``abel_move.data``."""

        with resources.files("abel_move.data").joinpath(_GESTURE_RESOURCE).open("r", encoding="utf-8") as handle:
            raw_data = json.load(handle)

        gestures = {
            name: GestureDefinition(
                name=name,
                description=payload.get("description", ""),
                positions=payload.get("positions"),
                velocities=payload.get("velocities"),
                accelerations=payload.get("accelerations"),
                sequence=payload.get("sequence"),
            )
            for name, payload in raw_data.items()
        }

        return cls(gestures)

    def names(self) -> List[str]:
        """Return the list of available gesture identifiers sorted alphabetically."""

        return sorted(self._gestures)

    def get(self, name: str) -> GestureDefinition:
        """Retrieve a gesture definition by name.

        Raises
        ------
        KeyError
            If the gesture name is unknown.
        """

        try:
            return self._gestures[name]
        except KeyError as exc:
            available = ", ".join(self.names()) or "<empty>"
            raise KeyError(f"Unknown gesture '{name}'. Available gestures: {available}") from exc

    def iter_positions(self) -> Iterator[GestureDefinition]:
        """Iterate over gestures that define explicit joint targets."""

        for gesture in self._gestures.values():
            if gesture.positions is not None:
                yield gesture

    def iter_sequences(self) -> Iterator[GestureDefinition]:
        """Iterate over gesture sequences (macros)."""

        for gesture in self._gestures.values():
            if gesture.is_sequence():
                yield gesture

    def __contains__(self, name: object) -> bool:  # pragma: no cover - simple container helper
        return name in self._gestures

    def __len__(self) -> int:  # pragma: no cover - trivial
        return len(self._gestures)

    def __iter__(self) -> Iterator[GestureDefinition]:  # pragma: no cover - convenience
        return iter(self._gestures.values())


DEFAULT_DATABASE = GestureDatabase.from_default_resource()
"""Pre-loaded database that can be reused by consumers."""
