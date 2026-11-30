"""What the feedback preview needs to know about one asset: name, template, base asset, unit variations, turn speeds."""

from __future__ import annotations

from dataclasses import dataclass, replace

DEFAULT_ROTATION_SPEED = 180.0  # deg/s, used when neither the asset nor its base chain sets one


@dataclass(frozen=True, slots=True)
class AssetRecord:
    """One asset as read from ``assets.xml`` or a mod patch.

    ``None`` fields are unset on this asset and inherit through ``base_guid`` (see ``AssetIndex.resolve``).
    ``variations`` keeps duplicates: they act as weights.
    """

    guid: int
    name: str = ""
    template: str = ""
    base_guid: int | None = None
    variations: tuple[str, ...] | None = None  # Values/Object/Variations/Item/Filename, data paths
    rotation_speed: float | None = None  # Values/Movement/RotationSpeed, deg/s
    spot_turn_speed: float | None = None  # Values/Movement/SpotTurnRotationSpeed, deg/s

    def inherit(self, base: AssetRecord) -> AssetRecord:
        """This record with every unset field taken from ``base`` (name and template included when empty)."""
        return replace(
            self,
            name=self.name or base.name,
            template=self.template or base.template,
            variations=self.variations if self.variations is not None else base.variations,
            rotation_speed=self.rotation_speed if self.rotation_speed is not None else base.rotation_speed,
            spot_turn_speed=self.spot_turn_speed if self.spot_turn_speed is not None else base.spot_turn_speed,
        )
