# SPDX-FileCopyrightText: 2026 Brad Barnett
#
# SPDX-License-Identifier: MIT

"""Build the package's wheel the way a release does, install it into a clean
venv, and play it.

    python tools/wheel_gate.py [--audiodsp SPEC]

The editable installs the test job uses cannot see a packaging mistake: they
serve lib/ straight off the disk, so a subpackage pyproject.toml forgets is
still importable there. v0.3.0 shipped exactly that -- the audioeffects wheel
left out `audioeffects.rebuilt`, and the published package failed on import.
This gate checks the artefact instead of the tree.

For lib/audioeffects it:

1. copies the package directory aside, writes the repo's VERSION into it (as
   the release reusable does) and runs `python -m build --wheel`;
2. fails if any .py or .pyi file under the source directory, or catalog.json or py.typed, is
   missing from the wheel;

then it makes one clean venv, installs audiodsp (default: the AUDIODSP_PIN
commit from git, as tests.yml does) and the wheel with --no-deps, and --
from outside the repo, with `python -I` so lib/ cannot leak in -- imports
the package, renders one effect by catalogue name, and loads every effect
class, and checks the removed `audioeffects.rebuilt` path stays gone.

Needs `build` in the interpreter that runs it. Exit status is non-zero on any
failure, and every failure is printed.
"""

import argparse
import os
import shutil
import subprocess
import sys
import tempfile
import zipfile
from email.parser import BytesParser
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
PACKAGES = ("audioeffects",)

SMOKE = r'''
import sys
from array import array
import audiocore
import audioeffects

if "site-packages" not in audioeffects.__file__:
    sys.exit("audioeffects imported from %s, not the installed wheel"
             % audioeffects.__file__)

RATE = 48000


def loudest(sample, blocks=8):
    peak = 0
    for _ in range(blocks):
        data = bytes(audiocore.get_buffer(sample)[1])
        for i in range(0, len(data) - 1, 2):
            value = int.from_bytes(data[i:i + 2], "little", signed=True)
            peak = max(peak, abs(value))
    return peak


values = array("h")
for frame in range(4096):
    values.append(((frame * 61) % 401 - 200) * 50)
    values.append(((frame * 78) % 401 - 200) * 50)
signal = audiocore.RawSample(values, sample_rate=RATE, channel_count=2)
effect = audioeffects.create("Flanger", signal, RATE)
peak = loudest(effect.output)
print("audioeffects Flanger peak", peak)
if not peak:
    sys.exit("Flanger rendered silence")

names = sorted(audioeffects.ALL)
missing = [name for name in names if getattr(audioeffects, name, None) is None]
if len(names) != 45 or missing:
    sys.exit("effect classes did not load: %r" % (missing or names,))
print("effect classes load:", len(names))

# The old `audioeffects.rebuilt` import path is gone.
try:
    __import__("audioeffects.rebuilt.reverb")
except ImportError:
    print("audioeffects.rebuilt is gone")
else:
    sys.exit("audioeffects.rebuilt still imports")
print("wheel smoke: ok")
'''


def audiodsp_pin():
    for line in (ROOT / "AUDIODSP_PIN").read_text().splitlines():
        line = line.strip()
        if line and not line.startswith("#"):
            return line.split()[0]
    sys.exit("AUDIODSP_PIN has no pin line")


def run(*args, **kwargs):
    shown = ["<smoke script>" if a is SMOKE else str(a) for a in args]
    print("+", " ".join(shown), flush=True)
    return subprocess.run([str(a) for a in args], **kwargs)


def build_wheel(package, work):
    source = ROOT / "lib" / package
    staged = work / "src" / package
    shutil.copytree(source, staged, ignore=shutil.ignore_patterns(
        "__pycache__", "*.egg-info", "build", "dist"))
    shutil.copy(ROOT / "VERSION", staged / "VERSION")
    # List what was staged, and before building: the copy drops build/, dist/
    # and *.egg-info, which in a working checkout hold stale .py copies no
    # wheel should carry (38 false MISSING lines once), and `build` then
    # writes a build/ of its own into the staged tree.
    expected = {package + "/" + path.relative_to(staged).as_posix()
                for path in staged.rglob("*.py")
                if "__pycache__" not in path.parts}
    # catalog.json is the one data file a DAW or MIDI host reads from the wheel.
    expected.add(package + "/catalog.json")
    # The type stubs and the marker that tells a type checker to read them.
    expected.add(package + "/py.typed")
    expected.update(package + "/" + path.relative_to(staged).as_posix()
                    for path in staged.rglob("*.pyi"))
    out = work / "dist"
    run(sys.executable, "-m", "build", "--wheel", "--outdir", out, staged,
        check=True, stdout=subprocess.DEVNULL)
    wheel = next(out.glob("omnipython_%s-*.whl" % package))

    with zipfile.ZipFile(wheel) as archive:
        shipped = set(archive.namelist())
        (metadata,) = [name for name in shipped if name.endswith(".dist-info/METADATA")]
        dependencies = BytesParser().parsebytes(archive.read(metadata)).get_all("Requires-Dist", [])
        expected_dependencies = [
            line.split("#", 1)[0].strip()
            for line in (source / "requirements.txt").read_text().splitlines()
        ]
        expected_dependencies = sorted(filter(None, expected_dependencies))
        if sorted(dependencies) != expected_dependencies:
            raise SystemExit(f"{wheel.name}: dependencies {dependencies} differ from "
                             f"requirements.txt {expected_dependencies}")
        print(f"{wheel.name}: dependencies match {expected_dependencies}")
    missing = sorted(expected - shipped)
    for name in missing:
        print("MISSING from %s: %s" % (wheel.name, name))
    print("%s: %d of %d source modules in the wheel"
          % (wheel.name, len(expected) - len(missing), len(expected)))
    return wheel, missing


def main():
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument(
        "--audiodsp",
        help="pip requirement for audiodsp (default: the AUDIODSP_PIN commit)")
    args = parser.parse_args()
    audiodsp = args.audiodsp or (
        "git+https://github.com/PyDevices/audiodsp@"
        + audiodsp_pin())

    failures = []
    with tempfile.TemporaryDirectory(prefix="wheel-gate-") as tmp:
        work = Path(tmp)
        wheels = []
        for package in PACKAGES:
            wheel, missing = build_wheel(package, work)
            wheels.append(wheel)
            if missing:
                failures.append("%s wheel is missing %d module(s)"
                                % (package, len(missing)))

        venv = work / "venv"
        run(sys.executable, "-m", "venv", venv, check=True)
        python = venv / ("Scripts/python.exe" if os.name == "nt"
                         else "bin/python")
        run(python, "-m", "pip", "install", "-q",
            "--disable-pip-version-check", audiodsp, check=True)
        run(python, "-m", "pip", "install", "-q",
            "--disable-pip-version-check", "--no-deps", *wheels, check=True)

        smoke = run(python, "-I", "-c", SMOKE, cwd=work)
        if smoke.returncode:
            failures.append("installed wheels failed the smoke run")

    for failure in failures:
        print("FAIL", failure)
    if failures:
        return 1
    print("wheel gate: ok")
    return 0


if __name__ == "__main__":
    sys.exit(main())
