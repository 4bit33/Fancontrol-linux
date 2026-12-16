"""Configurations written before NVMe drives had identifiers of their own."""

import json

from fancontrol.core.migrate import migrate_ids
from fancontrol.core.models import Config, GraphCurve
from fancontrol.daemon.service import FanControlService
from fancontrol.hw.hwmon import HwmonBackend
from fancontrol.hw.registry import HardwareRegistry

OLD = "hwmon:nvme-nvme:temp1"
FIRST = "hwmon:nvme-pci-0000_02_00.0:temp1"


def with_nvme_drives(simulator, tmp_path, count):
    """The simulated machine plus drives laid out as the kernel does."""

    sysfs = tmp_path / "sys"
    (sysfs / "bus" / "pci").mkdir(parents=True)
    (sysfs / "class" / "nvme").mkdir(parents=True)
    for index, address in enumerate(["0000:02:00.0", "0000:79:00.0"][:count]):
        pci = sysfs / "devices" / "pci0000:00" / address
        controller = pci / "nvme" / f"nvme{index}"
        chip = controller / f"hwmon{90 + index}"
        chip.mkdir(parents=True)
        (pci / "subsystem").symlink_to(sysfs / "bus" / "pci")
        (controller / "subsystem").symlink_to(sysfs / "class" / "nvme")
        (chip / "name").write_text("nvme\n")
        (chip / "temp1_input").write_text("30000\n")
        (simulator.root / chip.name).symlink_to(chip)
    registry = HardwareRegistry(backends=[HwmonBackend(root=simulator.root)])
    registry.discover()
    return registry


def old_config() -> Config:
    config = Config()
    config.curves.append(GraphCurve(id="disk", name="Disk", sensor_id=OLD))
    config.sensor_names[OLD] = "Boot drive"
    config.hidden_sensors.append(OLD)
    return config


def test_with_one_drive_every_reference_moves(simulator, tmp_path):
    config = old_config()
    assert migrate_ids(config, with_nvme_drives(simulator, tmp_path, 1))
    assert config.curves[0].sensor_id == FIRST
    assert config.sensor_names == {FIRST: "Boot drive"}
    assert config.hidden_sensors == [FIRST]


def test_with_two_drives_the_old_identifier_is_left_alone(simulator, tmp_path):
    # Either drive could have been meant, and guessing could put a curve on
    # the wrong one; left alone, the curve gets the failsafe speed instead.
    config = old_config()
    assert not migrate_ids(config, with_nvme_drives(simulator, tmp_path, 2))
    assert config.curves[0].sensor_id == OLD


def test_the_daemon_moves_an_old_configuration_and_saves_it(simulator, tmp_path):
    registry = with_nvme_drives(simulator, tmp_path, 1)
    path = tmp_path / "config.json"
    FanControlService(config_path=path, registry=registry).start()
    data = json.loads(path.read_text())
    data["sensor_names"] = {OLD: "Boot drive"}
    path.write_text(json.dumps(data))

    service = FanControlService(config_path=path, registry=registry)
    service.start()

    assert service.get_config()["sensor_names"] == {FIRST: "Boot drive"}
    assert json.loads(path.read_text())["sensor_names"] == {FIRST: "Boot drive"}
