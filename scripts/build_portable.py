"""Build a clean one-folder Windows bundle and an archive without user data."""

from __future__ import annotations

import os
import stat
import subprocess
import sys
import zipfile
from datetime import datetime
from pathlib import Path
from shutil import copy2, rmtree
from uuid import uuid4


ROOT = Path(__file__).resolve().parents[1]
PROGRAM = ("_internal", "LICENSE", "NodeBridge.exe")


def install(bundle: Path, dist: Path, pending: Path | None = None) -> None:
    """Swap program files only. The live profile never moves, even on failure."""
    live = dist / "NodeBridge"
    if set(p.name for p in bundle.iterdir()) != set(PROGRAM):
        raise ValueError("Unexpected portable bundle contents")
    if not (bundle / "_internal").is_dir() or not all((bundle / p).is_file() for p in PROGRAM[1:]):
        raise ValueError("Incomplete portable bundle")
    live.mkdir(parents=True, exist_ok=True)
    if live.is_symlink() or live.is_junction():
        raise ValueError("Refusing to update a linked installation")
    exe = live / "NodeBridge.exe"
    if exe.exists():
        try:
            with exe.open("r+b"):
                pass
        except PermissionError as exc:
            raise PermissionError("Close the portable NodeBridge before rebuilding.") from exc
    backup = bundle.parent / "previous"
    backup.mkdir()
    moved, installed = [], []
    try:
        for name in reversed(PROGRAM):
            if (live / name).exists():
                (live / name).rename(backup / name)
                moved.append(name)
        for name in PROGRAM:
            (bundle / name).rename(live / name)
            installed.append(name)
        if pending is not None:
            pending.replace(dist / "NodeBridge-portable.zip")
    except BaseException:
        for name in reversed(installed):
            (live / name).rename(bundle / name)
        for name in reversed(moved):
            (backup / name).rename(live / name)
        raise
    def retry_readonly(function, path, error):
        if not isinstance(error, PermissionError):
            raise error
        os.chmod(path, stat.S_IWRITE)
        function(path)

    try:
        rmtree(backup, onexc=retry_readonly)
    except OSError as exc:
        print(f"Previous build cleanup incomplete: {backup} ({exc})", file=sys.stderr)


def main() -> None:
    if sys.platform != "win32":
        raise SystemExit("Build the Windows edition on Windows.")
    run_id = datetime.now().strftime("%Y%m%d-%H%M%S") + "-" + uuid4().hex[:6]
    work_dir = ROOT / "build" / "portable-builds" / run_id
    bundle = work_dir / "stage" / "NodeBridge"
    log_path = ROOT / "build" / "build_portable_latest.log"
    log_path.parent.mkdir(parents=True, exist_ok=True)
    env = os.environ.copy()
    env.update(PYTHONUTF8="1", PYTHONIOENCODING="utf-8")
    print(f"Building {run_id}; UTF-8 build log: {log_path}", flush=True)
    with log_path.open("wb") as log:
        log.write(f"NodeBridge portable build {run_id}\n".encode("utf-8"))
        log.flush()
        subprocess.run(
            [sys.executable, str(ROOT / "scripts" / "update_translations.py")],
            cwd=ROOT, check=True, env=env, stdout=log, stderr=subprocess.STDOUT,
        )
        subprocess.run(
            [sys.executable, "-m", "PyInstaller", "--clean", "--noconfirm",
             "--workpath", str(work_dir),
             "--distpath", str(bundle.parent), str(ROOT / "nodebridge.spec")],
            cwd=ROOT, check=True, env=env,
            stdout=log, stderr=subprocess.STDOUT,
        )
    if not (bundle / "NodeBridge.exe").is_file():
        raise SystemExit("The portable executable was not built.")
    copy2(ROOT / "LICENSE", bundle / "LICENSE")
    archive = ROOT / "dist" / "NodeBridge-portable.zip"
    pending = work_dir / archive.name
    with zipfile.ZipFile(pending, "w", compression=zipfile.ZIP_DEFLATED, compresslevel=6) as output:
        for path in bundle.rglob("*"):
            if not path.is_file():
                continue
            relative = path.relative_to(bundle)
            if relative.parts[0].lower() == "data":
                continue
            output.write(path, Path("NodeBridge") / relative)
    with zipfile.ZipFile(pending) as check:
        if check.testzip() is not None:
            raise ValueError("Portable archive failed integrity verification")
    install(bundle, archive.parent, pending)
    bundle = archive.parent / "NodeBridge"
    with log_path.open("ab") as log:
        log.write(f"Portable folder: {bundle}\nPortable archive: {archive}\n".encode("utf-8"))
    print(f"Portable folder: {bundle}")
    print(f"Portable archive: {archive}")


if __name__ == "__main__":
    main()
