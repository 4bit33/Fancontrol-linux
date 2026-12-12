from fancontrol.hw.hwmon import ENABLE_MANUAL, HwmonPwmOutput


def test_discovers_the_simulated_chips(registry):
    chips = {sensor.device.chip for sensor in registry.temps.values()}
    assert {"nct6798", "k10temp", "amdgpu", "nvme"} <= chips


def test_identifiers_carry_the_chip_name_not_the_hwmon_number(registry):
    assert any(sensor_id.startswith("hwmon:nct6798") for sensor_id in registry.temps)
    assert not any(":hwmon0:" in sensor_id for sensor_id in registry.temps)


def test_labels_are_used_as_sensor_names(registry):
    names = {sensor.name for sensor in registry.temps.values()}
    assert "CPU fan zone" in names
    assert "Tctl" in names


def test_chips_without_pwm_expose_no_controls(registry):
    for control_id, control in registry.controls.items():
        assert control.device.chip in {"nct6798", "amdgpu"}


def test_reading_a_temperature(registry):
    sensor = next(s for s in registry.temps.values() if s.name == "CPU fan zone")
    value = sensor.read()
    assert value is not None and 20 < value < 110


def test_acquire_switches_the_chip_into_manual_mode(registry):
    control = next(iter(registry.controls.values()))
    assert isinstance(control, HwmonPwmOutput)
    assert control.enable_path is not None
    assert control.enable_path.read_text().strip() == "2"

    control.acquire()
    assert control.enable_path.read_text().strip() == str(ENABLE_MANUAL)

    control.set_percent(75)
    assert abs(control.read_percent() - 75) < 1

    control.release()
    # The firmware's original mode has to come back, otherwise a crash would
    # leave the machine with the fans stuck wherever we left them.
    assert control.enable_path.read_text().strip() == "2"


def test_release_all_restores_every_control(registry):
    for control in registry.controls.values():
        control.acquire()
    registry.release_all()
    for control in registry.controls.values():
        assert not control.acquired


def test_implausible_temperatures_are_reported_as_unavailable(registry, simulator):
    sensor = next(iter(registry.temps.values()))
    sensor.path.write_text("-273000\n")
    assert sensor.read() is None


def _sysfs_device(root, path, subsystem):
    device = root / "devices" / path
    device.mkdir(parents=True, exist_ok=True)
    (root / subsystem).mkdir(parents=True, exist_ok=True)
    if not (device / "subsystem").exists():
        (device / "subsystem").symlink_to(root / subsystem)
    return device


def test_two_nvme_drives_get_separate_identifiers(tmp_path):
    # NVMe sits at .../<pci>/nvme/nvme0/hwmon1, not .../<device>/hwmon/hwmon1;
    # both drives used to come out as "nvme-nvme", so one hid the other.
    from fancontrol.hw.hwmon import _device_key

    keys = []
    for address, controller in (("0000:02:00.0", "nvme0"), ("0000:79:00.0", "nvme1")):
        _sysfs_device(tmp_path, f"pci0000:00/{address}", "bus/pci")
        nvme = _sysfs_device(tmp_path, f"pci0000:00/{address}/nvme/{controller}", "class/nvme")
        (nvme / "hwmon9").mkdir()
        keys.append(_device_key(nvme / "hwmon9", "nvme"))

    assert keys == ["nvme-pci-0000_02_00.0", "nvme-pci-0000_79_00.0"]


def test_usual_layout_keeps_its_identifier(tmp_path):
    from fancontrol.hw.hwmon import _device_key

    chip = _sysfs_device(tmp_path, "platform/nct6687.2592", "bus/platform") / "hwmon" / "hwmon4"
    chip.mkdir(parents=True)
    assert _device_key(chip, "nct6687") == "nct6687-platform-nct6687.2592"
