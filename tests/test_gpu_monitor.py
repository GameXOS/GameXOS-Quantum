import os
import subprocess
import tempfile
import unittest
from pathlib import Path

BIN = Path(__file__).resolve().parents[1] / "config/includes.chroot/usr/local/bin/quantum-gpu"


class GpuMonitorTest(unittest.TestCase):
    def monitor(self, root):
        return subprocess.check_output(
            ["sh", str(BIN), "monitor"], text=True,
            env={**os.environ, "QUANTUM_DRM_ROOT": str(root)})

    def test_bound_and_unbound_cards(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            for name in ("card0", "card12", "card0-HDMI-A-1", "card1foo2"):
                (root / name / "device").mkdir(parents=True)
            device = root / "card0/device"
            (device / "driver").symlink_to("/sys/bus/pci/drivers/amdgpu")
            (device / "gpu_busy_percent").write_text("42\n")
            output = self.monitor(root)
            self.assertIn("card0\n  driver: amdgpu", output)
            self.assertIn("gpu_busy_percent: 42", output)
            self.assertIn("card12\n  driver: unbound-or-unavailable", output)
            self.assertNotIn("HDMI", output)
            self.assertNotIn("foo", output)

    def test_no_cards(self):
        with tempfile.TemporaryDirectory() as tmp:
            self.assertEqual(self.monitor(tmp), "No DRM GPU device detected.\n")

    def test_temperature_sensor_identity_and_invalid_values(self):
        with tempfile.TemporaryDirectory() as tmp:
            device = Path(tmp) / "card0/device"
            for name, value in (("hwmon0", "42000"), ("hwmon1", "-1000"),
                                ("hwmon2", "invalid")):
                sensor = device / "hwmon" / name
                sensor.mkdir(parents=True)
                (sensor / "temp1_input").write_text(value + "\n")
                (sensor / "temp1_label").write_text("edge\n")
            output = self.monitor(tmp)
            self.assertIn("hwmon0/temp1_input: 42000 mC", output)
            self.assertIn("hwmon1/temp1_input: -1000 mC", output)
            self.assertIn("label: edge", output)
            self.assertNotIn("hwmon2/temp1_input", output)

    def test_invalid_utilization_and_vram(self):
        with tempfile.TemporaryDirectory() as tmp:
            device = Path(tmp) / "card0/device"
            device.mkdir(parents=True)
            for busy in ("101", "-1", "unknown", "42.5", ""):
                (device / "gpu_busy_percent").write_text(busy + "\n")
                (device / "mem_info_vram_total").write_text("invalid\n")
                (device / "mem_info_vram_used").write_text("-1\n")
                output = self.monitor(tmp)
                self.assertNotIn("gpu_busy_percent:", output)
                self.assertNotIn("mem_info_vram_total:", output)
                self.assertNotIn("mem_info_vram_used:", output)
            for busy in ("0", "100"):
                (device / "gpu_busy_percent").write_text(busy + "\n")
                (device / "mem_info_vram_total").write_text("8589934592\n")
                (device / "mem_info_vram_used").write_text("0\n")
                output = self.monitor(tmp)
                self.assertIn("gpu_busy_percent: " + busy, output)
                self.assertIn("mem_info_vram_total: 8589934592", output)
                self.assertIn("mem_info_vram_used: 0", output)

    def test_runtime_power_state(self):
        with tempfile.TemporaryDirectory() as tmp:
            power = Path(tmp) / "card0/device/power"
            power.mkdir(parents=True)
            status = power / "runtime_status"
            for state in ("active", "suspended", "suspending", "resuming",
                          "unsupported", "error"):
                status.write_text(state + "\n")
                self.assertIn("runtime_status: " + state, self.monitor(tmp))
                self.assertEqual(status.read_text(), state + "\n")
            for state in ("", "invalid", "active\nsuspended"):
                status.write_text(state + "\n")
                self.assertNotIn("runtime_status:", self.monitor(tmp))
            status.unlink()
            self.assertNotIn("runtime_status:", self.monitor(tmp))

    def test_pci_identifiers(self):
        with tempfile.TemporaryDirectory() as tmp:
            device = Path(tmp) / "card0/device"
            device.mkdir(parents=True)
            (device / "vendor").write_text("0x8086\n")
            (device / "device").write_text("0xABcd\n")
            output = self.monitor(tmp)
            self.assertIn("vendor: 0x8086", output)
            self.assertIn("device: 0xABcd", output)
            for invalid in ("", "unknown", "0x123", "0x12345", "0xGGGG",
                            "0x1234\n0x5678"):
                for key in ("vendor", "device"):
                    (device / key).write_text(invalid + "\n")
                output = self.monitor(tmp)
                self.assertNotIn("vendor:", output)
                self.assertNotIn("device:", output)

    def test_pci_subsystem_and_revision(self):
        with tempfile.TemporaryDirectory() as tmp:
            device = Path(tmp) / "card0/device"
            device.mkdir(parents=True)
            self.assertNotIn("revision:", self.monitor(tmp))
            for key, value in (("subsystem_vendor", "0x1028"),
                               ("subsystem_device", "0xABcd"),
                               ("revision", "0x0A")):
                path = device / key
                path.write_text(value + "\n")
                self.assertIn(key + ": " + value, self.monitor(tmp))
                for invalid in ("", "unknown", "0xG1", "0x12345", "0x12\n0x34"):
                    path.write_text(invalid + "\n")
                    self.assertNotIn(key + ":", self.monitor(tmp))
                path.unlink()

    def test_pci_class_and_boot_vga(self):
        with tempfile.TemporaryDirectory() as tmp:
            device = Path(tmp) / "card0/device"
            device.mkdir(parents=True)
            for key, valid, invalid in (
                ("class", ("0x030000", "0x0302AB"), ("0x0300", "0x03000G", "0x0300000", "0x030000\n0x030200")),
                ("boot_vga", ("0", "1"), ("2", "-1", "01", "1\n0")),
            ):
                path = device / key
                self.assertNotIn(key + ":", self.monitor(tmp))
                for value in valid:
                    path.write_text(value + "\n")
                    self.assertIn(key + ": " + value, self.monitor(tmp))
                    self.assertEqual(path.read_text(), value + "\n")
                for value in ("", "unknown", *invalid):
                    path.write_text(value + "\n")
                    self.assertNotIn(key + ":", self.monitor(tmp))
                path.unlink()

    def test_pcie_link_width(self):
        with tempfile.TemporaryDirectory() as tmp:
            device = Path(tmp) / "card0/device"
            device.mkdir(parents=True)
            for key in ("current_link_width", "max_link_width"):
                path = device / key
                self.assertNotIn(key + ":", self.monitor(tmp))
                for value in ("1", "2", "4", "8", "12", "16", "32"):
                    path.write_text(value + "\n")
                    self.assertIn(key + ": " + value + "\n", self.monitor(tmp))
                    self.assertEqual(path.read_text(), value + "\n")
                for value in ("", "0", "-1", "3", "64", "unknown", "1\n2"):
                    path.write_text(value + "\n")
                    self.assertNotIn(key + ":", self.monitor(tmp))
                path.unlink()

    def test_pcie_link_speed(self):
        with tempfile.TemporaryDirectory() as tmp:
            device = Path(tmp) / "card0/device"
            device.mkdir(parents=True)
            for key in ("current_link_speed", "max_link_speed"):
                path = device / key
                self.assertNotIn(key + ":", self.monitor(tmp))
                for rate in ("2.5", "5.0", "8.0", "16.0", "32.0", "64.0", "128.0"):
                    value = rate + " GT/s PCIe"
                    path.write_text(value + "\n")
                    self.assertIn(key + ": " + value + "\n", self.monitor(tmp))
                    self.assertEqual(path.read_text(), value + "\n")
                for value in ("", "Unknown", "0 GT/s PCIe", "8.0 GB/s", "8.0 GT/s PCIe\nextra"):
                    path.write_text(value + "\n")
                    self.assertNotIn(key + ":", self.monitor(tmp))
                path.unlink()

    def test_memory_utilization_and_gtt(self):
        with tempfile.TemporaryDirectory() as tmp:
            device = Path(tmp) / "card0/device"
            device.mkdir(parents=True)
            for key, valid, invalid in (
                ("mem_busy_percent", ("0", "42", "100"), ("101", "-1", "4.2")),
                ("mem_info_gtt_total", ("0", "17179869184"), ("-1", "1.5")),
                ("mem_info_gtt_used", ("0", "4294967296"), ("-1", "1.5")),
            ):
                path = device / key
                self.assertNotIn(key + ":", self.monitor(tmp))
                for value in valid:
                    path.write_text(value + "\n")
                    self.assertIn(key + ": " + value + "\n", self.monitor(tmp))
                    self.assertEqual(path.read_text(), value + "\n")
                for value in ("", "unknown", "1\n2", *invalid):
                    path.write_text(value + "\n")
                    self.assertNotIn(key + ":", self.monitor(tmp))
                path.unlink()

    def test_visible_vram(self):
        with tempfile.TemporaryDirectory() as tmp:
            device = Path(tmp) / "card0/device"
            device.mkdir(parents=True)
            for key in ("mem_info_vis_vram_total", "mem_info_vis_vram_used"):
                path = device / key
                self.assertNotIn(key + ":", self.monitor(tmp))
                for value in ("0", "268435456", "17179869184"):
                    path.write_text(value + "\n")
                    self.assertIn(key + ": " + value + "\n", self.monitor(tmp))
                    self.assertEqual(path.read_text(), value + "\n")
                for value in ("", "-1", "1.5", "unknown", "1\n2"):
                    path.write_text(value + "\n")
                    self.assertNotIn(key + ":", self.monitor(tmp))
                path.unlink()

    def test_bus_and_pci_address(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            card = root / "card0"
            card.mkdir()
            device = root / "0000:03:00.1"
            device.mkdir()
            (card / "device").symlink_to(device)
            (device / "subsystem").symlink_to("/sys/bus/pci")
            output = self.monitor(root)
            self.assertIn("bus: pci\n", output)
            self.assertIn("pci_address: 0000:03:00.1\n", output)
            (card / "device").unlink()
            platform = root / "gpu-platform"
            platform.mkdir()
            (card / "device").symlink_to(platform)
            (platform / "subsystem").symlink_to("/sys/bus/platform")
            output = self.monitor(root)
            self.assertIn("bus: platform\n", output)
            self.assertNotIn("pci_address:", output)
            (platform / "subsystem").unlink()
            (platform / "subsystem").symlink_to("/sys/bus/invalid")
            self.assertNotIn("bus:", self.monitor(root))

    def test_runtime_power_accounting(self):
        with tempfile.TemporaryDirectory() as tmp:
            power = Path(tmp) / "card0/device/power"
            power.mkdir(parents=True)
            for key in ("runtime_active_time", "runtime_suspended_time"):
                path = power / key
                self.assertNotIn(key + ":", self.monitor(tmp))
                for value in ("0", "42", "4294967296"):
                    path.write_text(value + "\n")
                    self.assertIn(key + ": " + value + " ms\n", self.monitor(tmp))
                    self.assertEqual(path.read_text(), value + "\n")
                for value in ("", "-1", "1.5", "unknown", "1\n2"):
                    path.write_text(value + "\n")
                    self.assertNotIn(key + ":", self.monitor(tmp))
                path.unlink()

    def test_runtime_pm_control(self):
        with tempfile.TemporaryDirectory() as tmp:
            power = Path(tmp) / "card0/device/power"
            power.mkdir(parents=True)
            control = power / "control"
            self.assertNotIn("runtime_pm_control:", self.monitor(tmp))
            for value in ("auto", "on"):
                control.write_text(value + "\n")
                self.assertIn("runtime_pm_control: " + value + "\n", self.monitor(tmp))
                self.assertEqual(control.read_text(), value + "\n")
            for value in ("", "off", "unknown", "auto\non"):
                control.write_text(value + "\n")
                self.assertNotIn("runtime_pm_control:", self.monitor(tmp))
                self.assertEqual(control.read_text(), value + "\n")

    def test_runtime_autosuspend_delay(self):
        with tempfile.TemporaryDirectory() as tmp:
            power = Path(tmp) / "card0/device/power"
            power.mkdir(parents=True)
            delay = power / "autosuspend_delay_ms"
            self.assertNotIn("autosuspend_delay_ms:", self.monitor(tmp))
            for value in ("-1", "0", "2000", "2147483647"):
                delay.write_text(value + "\n")
                self.assertIn("autosuspend_delay_ms: " + value + " ms\n", self.monitor(tmp))
                self.assertEqual(delay.read_text(), value + "\n")
            for value in ("", "-2", "unknown", "1.5", "1\n2"):
                delay.write_text(value + "\n")
                self.assertNotIn("autosuspend_delay_ms:", self.monitor(tmp))
                self.assertEqual(delay.read_text(), value + "\n")

    def test_fan_tachometers_are_read_only(self):
        with tempfile.TemporaryDirectory() as tmp:
            hwmon = Path(tmp) / "card0/device/hwmon"
            for name, value in (("hwmon0", "0"), ("hwmon1", "2400")):
                sensor = hwmon / name
                sensor.mkdir(parents=True)
                (sensor / "fan1_input").write_text(value + "\n")
                (sensor / "pwm1").write_text("128\n")
                (sensor / "pwm1_enable").write_text("2\n")
            sensor = hwmon / "hwmon1"
            for name, value in (("fan2_input", "-1"), ("fan3_input", "unknown"),
                                ("fan4_input", "1\n2"), ("fan5bad_input", "900"),
                                ("fan6_input", ""), ("fan7_input", "1.5")):
                (sensor / name).write_text(value + "\n")
            before = {p: p.read_bytes() for p in hwmon.rglob("*") if p.is_file()}
            output = self.monitor(tmp)
            self.assertIn("hwmon0/fan1_input: 0 RPM\n", output)
            self.assertIn("hwmon1/fan1_input: 2400 RPM\n", output)
            for name in ("fan2", "fan3", "fan4", "fan5", "fan6", "fan7", "pwm"):
                self.assertNotIn(name, output)
            self.assertEqual(before, {p: p.read_bytes() for p in before})

    def test_power_measurements_are_read_only(self):
        with tempfile.TemporaryDirectory() as tmp:
            sensor = Path(tmp) / "card0/device/hwmon/hwmon0"
            sensor.mkdir(parents=True)
            values = {"power1_average": "125000000", "power1_input": "0",
                      "power2_input": "4294967296", "power3_input": "-1",
                      "power4_average": "1.5", "power5bad_input": "42",
                      "power6_input": "1\n2", "power7_average": "",
                      "power1_cap": "150000000", "power1_cap_max": "200000000"}
            for name, value in values.items():
                (sensor / name).write_text(value + "\n")
            before = {p: p.read_bytes() for p in sensor.iterdir()}
            output = self.monitor(tmp)
            for name in ("power1_average", "power1_input", "power2_input"):
                self.assertIn(f"hwmon0/{name}: {values[name]} uW\n", output)
            for name in tuple(values)[3:]:
                self.assertNotIn(name, output)
            self.assertEqual(before, {p: p.read_bytes() for p in before})

    def test_energy_counters_are_read_only(self):
        with tempfile.TemporaryDirectory() as tmp:
            sensor = Path(tmp) / "card0/device/hwmon/hwmon0"
            sensor.mkdir(parents=True)
            values = {"energy1_input": "0", "energy2_input": "18446744073709551615",
                      "energy3_input": "-1", "energy4_input": "1.5",
                      "energy5bad_input": "42", "energy6_input": "1\n2",
                      "energy7_input": ""}
            for name, value in values.items():
                (sensor / name).write_text(value + "\n")
            before = {p: p.read_bytes() for p in sensor.iterdir()}
            output = self.monitor(tmp)
            for name in ("energy1_input", "energy2_input"):
                self.assertIn(f"hwmon0/{name}: {values[name]} uJ\n", output)
            for name in tuple(values)[2:]:
                self.assertNotIn(name, output)
            self.assertEqual(before, {p: p.read_bytes() for p in before})

    def test_clock_frequency_telemetry_is_read_only(self):
        with tempfile.TemporaryDirectory() as tmp:
            sensor = Path(tmp) / "card0/device/hwmon/hwmon0"
            sensor.mkdir(parents=True)
            values = {"freq1_input": "2500000000", "freq2_input": "0",
                      "freq3_input": "4294967296", "freq4_input": "-1",
                      "freq5bad_input": "42", "freq6_input": "1.5",
                      "freq7_input": "1\n2", "freq8_input": "",
                      "freq1_max": "3000000000"}
            for name, value in values.items():
                (sensor / name).write_text(value + "\n")
            before = {p: p.read_bytes() for p in sensor.iterdir()}
            output = self.monitor(tmp)
            for name in tuple(values)[:3]:
                self.assertIn(f"hwmon0/{name}: {values[name]} Hz\n", output)
            for name in tuple(values)[3:]:
                self.assertNotIn(name, output)
            self.assertEqual(before, {p: p.read_bytes() for p in before})

    def test_temperature_sensor_names_are_validated(self):
        with tempfile.TemporaryDirectory() as tmp:
            sensor = Path(tmp) / "card0/device/hwmon/hwmon0"
            sensor.mkdir(parents=True)
            values = {"temp1_input": "42000", "temp12_input": "-5000",
                      "temp2bad_input": "99000", "temp3_extra_input": "1000",
                      "temp4_crit": "95000", "temp5_input": "invalid"}
            for name, value in values.items():
                (sensor / name).write_text(value + "\n")
            before = {p: p.read_bytes() for p in sensor.iterdir()}
            output = self.monitor(tmp)
            self.assertIn("hwmon0/temp1_input: 42000 mC\n", output)
            self.assertIn("hwmon0/temp12_input: -5000 mC\n", output)
            for name in tuple(values)[2:]:
                self.assertNotIn(name, output)
            self.assertEqual(before, {p: p.read_bytes() for p in before})

    def test_temperature_labels_are_single_printable_lines(self):
        with tempfile.TemporaryDirectory() as tmp:
            sensor = Path(tmp) / "card0/device/hwmon/hwmon0"
            sensor.mkdir(parents=True)
            (sensor / "temp1_input").write_text("42000\n")
            label = sensor / "temp1_label"
            for value in ("GPU edge", "Junction (GPU)"):
                label.write_text(value + "\n")
                self.assertIn("label: " + value + "\n", self.monitor(tmp))
            for value in ("", "edge\n  driver: fake", "edge\tbad", "edge\x1b[31m"):
                label.write_text(value + "\n")
                before = label.read_bytes()
                output = self.monitor(tmp)
                self.assertIn("temp1_input: 42000 mC\n", output)
                self.assertNotIn("label:", output)
                self.assertEqual(label.read_bytes(), before)
