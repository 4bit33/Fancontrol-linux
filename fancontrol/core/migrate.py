"""Move a configuration onto hardware identifiers that have changed.

NVMe drives used to share one identifier (``hwmon:nvme-nvme:temp1``) and now
have one each. An old identifier is rewritten only when exactly one device
on this machine used to have it: with two drives either could have been
meant, so it is left alone and logged rather than guessed.
"""

from __future__ import annotations

import logging

from ..hw.registry import HardwareRegistry
from .models import Config

log = logging.getLogger(__name__)


def migrate_ids(config: Config, registry: HardwareRegistry) -> bool:
    """Rewrite old identifiers in ``config`` in place; True if any moved."""

    moved: dict[str, list[str]] = {}
    for item in [*registry.temps.values(), *registry.fans.values(), *registry.controls.values()]:
        legacy_key = item.device.details.get("legacy_key")
        if legacy_key:
            old_id = item.id.replace(f":{item.device.key}:", f":{legacy_key}:", 1)
            moved.setdefault(old_id, []).append(item.id)

    changed = False

    def rename(old: str) -> str:
        nonlocal changed
        targets = moved.get(old, [])
        if len(targets) == 1:
            changed = True
            return targets[0]
        if len(targets) > 1:
            log.warning("configuration names %s, which could be any of %s; choose it again",
                        old, ", ".join(targets))
        return old

    for curve in config.curves:
        if getattr(curve, "sensor_id", ""):
            curve.sensor_id = rename(curve.sensor_id)
    for control in config.controls:
        control.output_id = rename(control.output_id)
        control.fan_sensor_id = rename(control.fan_sensor_id)
        control.firmware_sensor_id = rename(control.firmware_sensor_id)
    config.sensor_names = {rename(k): v for k, v in config.sensor_names.items()}
    config.hidden_sensors = list(dict.fromkeys(rename(s) for s in config.hidden_sensors))
    return changed
