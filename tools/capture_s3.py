"""labs / LR3: record a confirmed S3 run without changing the STM32 firmware.

Run from the repository root after starting a fresh Wokwi simulation.
Use the same --flood traffic pattern as the original capture_serial.py.
Keep the raw UART log separate from host messages and decoded statistics.
"""
import argparse
import csv
from datetime import datetime
from pathlib import Path
import re
import shutil
import subprocess
import sys
import time


class BadRun(Exception):
    pass


ROW = re.compile(rb"STAT name=(sample|jitter|loop|dump) n=(\d+) min_us=(\d+) avg_us=(\d+) max_us=(\d+)")
COUNTERS = re.compile(rb"MISSED n=(\d+) RX_OVERRUN n=(\d+)")
TICK = re.compile(rb"tick (\d+) t=(\d+)")
NAMES = ("sample", "jitter", "loop", "dump")


class Capture:
    def __init__(self, port, raw, note):
        self.port, self.raw, self.note = port, raw, note
        self.partial = b""
        self.active = False
        self.ack = False
        self.tick = self.last_tick = None
        self.dumps = self.errors = self.buttons = 0
        self.bursts = 0
        self.stats = {}
        self.counts = None
        self.collect = False
        self.s1 = False

    def line(self, msg):
        if self.active and msg.startswith(b"hello from STM32"):
            raise BadRun("Firmware restarted during capture. Start a new run.")
        if msg.startswith(b"hello from STM32 LAB") and msg != b"hello from STM32 LAB3":
            raise BadRun("Wrong firmware. Build and start LAB3.")
        if msg.startswith(b"SCENARIO "):
            if msg == b"SCENARIO S3":
                self.ack = self.active = True
                self.note("SCENARIO S3 confirmed")
            elif self.active:
                raise BadRun("Scenario changed during S3.")
            elif msg == b"SCENARIO S1":
                self.s1 = True
        m = TICK.fullmatch(msg)
        if m:
            tick = int(m[2])
            if self.active and self.last_tick is not None and tick < self.last_tick:
                raise BadRun("Clock restarted during capture.")
            self.last_tick = tick
            if self.active:
                self.tick = tick
        if not self.active:
            return
        if msg == b"DUMP DONE":
            self.dumps += 1
            if self.dumps == 1:
                self.note("DUMP DONE confirmed")
        if msg == b"ERR command":
            self.errors += 1
        if msg.startswith(b"BUTTON mode="):
            self.buttons += 1
        if msg.startswith(b"ERROR imu="):
            raise BadRun("Sensor/ADC error: " + msg.decode("ascii", "replace"))
        if self.collect:
            row = ROW.fullmatch(msg)
            if row:
                name = row[1].decode()
                if name == "sample":
                    self.stats.clear()
                self.stats[name] = tuple(int(v) for v in row.groups()[1:])
            ct = COUNTERS.fullmatch(msg)
            if ct and set(self.stats) == set(NAMES):
                self.counts = (int(ct[1]), int(ct[2]))

    def poll(self):
        n = self.port.in_waiting
        if n:
            data = self.port.read(min(n, 16384))
            self.raw.write(data)
            self.raw.flush()
            parts = (self.partial + data).split(b"\n")
            self.partial = parts.pop()
            if len(self.partial) > 131072:
                raise BadRun("UART is sending data without line endings.")
            for part in parts:
                self.line(part.strip(b"\r"))
        else:
            time.sleep(0.004)

    def wait(self, seconds, until=None):
        end = time.monotonic() + seconds
        while time.monotonic() < end:
            self.poll()
            if until and until():
                return True
        return bool(until and until())

    def command(self, text, gap):
        # Flush an incomplete command, then pace control bytes individually.
        for v in ("\n" + text + "\n").encode("ascii"):
            self.port.write(bytes([v]))
            self.wait(gap)

    def arm(self):
        if not self.wait(8, lambda: self.last_tick is not None):
            raise BadRun("No tick from LAB3. Check Wokwi, UART port 4000 and other clients.")
        # S1 is a low-load control channel handshake. RESET has no ACK in LAB3.
        for gap in (0.030, 0.055, 0.090):
            self.command("S1", gap)
            if self.wait(2, lambda: self.s1):
                break
        if not self.s1:
            raise BadRun("No SCENARIO S1 handshake. No traffic burst sent.")
        self.note("S1 handshake OK")
        for gap in (0.035, 0.060, 0.090):
            self.command("RESET", gap)
            self.wait(0.15)
            self.command("S3", gap)
            if self.wait(2, lambda: self.ack):
                break
        if not self.ack:
            raise BadRun("No SCENARIO S3. No traffic burst sent.")
        if not self.wait(10, lambda: self.dumps > 0 and self.tick is not None):
            raise BadRun("S3 acknowledged but no DUMP DONE or tick. No traffic burst sent.")

    def load(self, seconds):
        t0 = self.tick
        start = time.monotonic()
        next_burst = start
        next_progress = 5
        self.note("START S3: press and release ARM / DISARM during transfers.")
        initial_dumps = self.dumps
        while self.tick - t0 < seconds * 1000:
            now = time.monotonic()
            if now - start > max(30, 4 * seconds + 10):
                raise BadRun("Simulated time stopped or advanced too slowly. Check tick.")
            if now >= next_burst:
                self.port.write(b"STATUS\n" * 8)
                self.bursts += 1
                next_burst = now + 0.100
            self.poll()
            elapsed = (self.tick - t0) / 1000
            if elapsed >= next_progress:
                self.note(f"S3 {elapsed:.1f}/{seconds}s  dumps={self.dumps}  BUTTON={self.buttons}  ERR={self.errors}")
                next_progress += 5
        self.note(f"LOAD END: firmware={self.tick-t0}ms host={time.monotonic()-start:.2f}s bursts={self.bursts} BUTTON={self.buttons}")
        if self.dumps <= initial_dumps:
            raise BadRun("No subsequent DUMP DONE during the load.")

    def finish(self):
        # Ask while in S3, after the burst stream has stopped. The main loop
        # can miss bytes during a dump, so sync each attempt to its end.
        self.wait(0.30)
        for attempt, gap in enumerate((0.025, 0.040, 0.060, 0.030), 1):
            previous = self.dumps
            if not self.wait(5, lambda: self.dumps > previous):
                raise BadRun("No new DUMP DONE before the STATS request.")
            self.stats.clear()
            self.counts = None
            self.collect = True
            self.command("STATS", gap)
            complete = self.wait(1.2, lambda: self.counts is not None)
            self.collect = False
            if complete:
                break
            self.note(f"STATS attempt {attempt} incomplete.")
        if self.counts is None:
            raise BadRun("Missing STAT rows or MISSED/RX_OVERRUN. Raw log preserved.")
        if any(self.stats[k][0] == 0 for k in NAMES):
            raise BadRun("S3 statistics have an empty sample, jitter, loop or dump set.")
        self.note(f"MISSED n={self.counts[0]} RX_OVERRUN n={self.counts[1]}")
        self.note(f"S3 totals: DUMP DONE={self.dumps} BUTTON={self.buttons} ERR command={self.errors}")
        self.active = False

    def execute(self, seconds):
        self.arm()
        self.load(seconds)
        self.finish()


def stamp(p):
    try:
        st = p.stat()
        return (st.st_mtime_ns, st.st_size)
    except FileNotFoundError:
        return None


def save_vcd(source, dst, before_stop, note):
    note("STOP WOKWI NOW. Waiting up to 120 s for a fresh wokwi.vcd ...")
    end = time.monotonic() + 120
    while time.monotonic() < end:
        time.sleep(0.5)
        state = stamp(source)
        if not state or state == before_stop or not state[1]:
            continue
        time.sleep(0.8)
        if stamp(source) != state:
            continue
        try:
            with source.open("rb") as src:
                if b"$timescale" not in src.read(65536):
                    continue
                src.seek(0)
                with dst.open("xb") as target:
                    shutil.copyfileobj(src, target)
        except PermissionError:
            if dst.exists():
                raise
            continue
        if stamp(source) != state or dst.stat().st_size != state[1]:
            raise BadRun("VCD changed while copying. Inspect the files before using them.")
        note("VCD copied: " + str(dst))
        return
    raise BadRun("VCD not refreshed. Check your analyzer and copy the correct file manually.")


def analyze_vcd(path, target, note):
    tool = Path("tools/analyze_vcd.py")
    if not tool.is_file():
        note("No analyzer from step 22. Inspect your VCD in PulseView.")
        return
    cmd = [sys.executable, str(tool), str(path)]
    with path.open("rb") as src:
        header = src.read(65536).split(b"$enddefinitions")[0]
    if b"Button" not in header and b"D3" in header:
        cmd += ["--button","D3","--led","D4","--scl","D0","--adc","D5"]
    result = subprocess.run(cmd, capture_output=True)
    if result.returncode != 0:
        note("VCD saved. Check channels in PulseView. " +
             result.stderr.decode("ascii", "replace")[-240:].strip())
        return
    with target.open("xb") as f:
        f.write(result.stdout)
    note(result.stdout.decode("ascii", "replace").strip())
    note("Check button/LED pairs and unpaired presses manually in PulseView.")


def main():
    p = argparse.ArgumentParser(description="Capture confirmed LAB3 S3 only, via Wokwi localhost:4000.")
    p.add_argument("--seconds", type=int, default=60, help="duration of load, measured by firmware ticks (default 60)")
    p.add_argument("--no-vcd", action="store_true", help="skip automatic copying; stop Wokwi and copy VCD manually")
    p.add_argument("--output", type=Path, help="new .log file, optional")
    a = p.parse_args()
    if a.seconds < 3:
        p.error("Use at least 3 seconds.")
    try:
        import serial
    except ImportError:
        p.error("Run: py -3 -m pip install -r tools/requirements.txt")
    if not hasattr(serial, "serial_for_url"):
        p.error("Python package pyserial required. Check py -3 -m pip show pyserial")
    if not Path("wokwi.toml").is_file():
        p.error("Open PowerShell in the labs project root.")
    tag = "lab3_S3_" + datetime.now().strftime("%Y%m%d_%H%M%S")
    raw = a.output or Path("docs/metrics") / (tag+".log")
    if raw.suffix.lower() != ".log":
        p.error("--output must end in .log")
    raw.parent.mkdir(parents=True, exist_ok=True)
    metrics = raw.with_suffix(".csv")
    info = raw.with_name(raw.stem+"-run.txt")
    summary = raw.with_name(raw.stem+"-vcd.txt")
    vcd = Path("docs/captures") / (raw.stem+".vcd")
    vcd.parent.mkdir(parents=True, exist_ok=True)
    if any(f.exists() for f in (raw, metrics, info, vcd, summary)):
        p.error("A file for this run already exists. Use a new name.")
    with info.open("x", encoding="utf-8") as out:
        def note(s):
            print(s, flush=True)
            print(s, file=out, flush=True)
        note("LAB3 S3 | " + str(raw) + " | " + datetime.now().isoformat(timespec="seconds"))
        note("Burst profile: 8 STATUS commands per 0.1 s of host time, target. RESET has no ACK.")
        try:
            result = subprocess.run(["git","rev-parse","HEAD"],capture_output=True,text=True)
            if not result.returncode:
                note("Git HEAD: " + result.stdout.strip())
        except OSError:
            pass
        try:
            with raw.open("xb") as f, serial.serial_for_url(
                "rfc2217://localhost:4000", baudrate=115200, timeout=0.05
            ) as port:
                job = Capture(port, f, note)
                job.execute(a.seconds)
            before = stamp(Path("wokwi.vcd"))
            with metrics.open("x", newline="", encoding="utf-8") as fp:
                writer = csv.writer(fp)
                writer.writerow(["source","metric","n","min_us","avg_us","max_us"])
                for name in NAMES:
                    writer.writerow([raw.name,name,*job.stats[name]])
            note("UART and CSV saved. Check the VCD and timing before accepting the run.")
            if a.no_vcd:
                note("Stop Wokwi. Copy the new VCD manually to " + str(vcd))
            else:
                save_vcd(Path("wokwi.vcd"),vcd,before,note)
                analyze_vcd(vcd,summary,note)
            note("DONE: " + raw.stem)
        except KeyboardInterrupt:
            note("Interrupted. Keep the partial run separate.")
            return 130
        except (BadRun, OSError, serial.SerialException) as exc:
            note("STOP: " + str(exc))
            note("Keep the partial files. Stop Wokwi before restarting.")
            return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
