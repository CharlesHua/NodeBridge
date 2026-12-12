import subprocess
import tempfile
import unittest
import zipfile
from pathlib import Path
from unittest.mock import patch

from scripts import build_portable


class PortableBuildTests(unittest.TestCase):
    def test_rebuild_leaves_existing_data_untouched_and_excludes_it_from_archive(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            data = root / "dist" / "NodeBridge" / "data"
            data.mkdir(parents=True)
            (data / "sites.json").write_text("private", encoding="utf-8")
            (root / "LICENSE").write_text("license", encoding="utf-8")

            def fake_build(args, **_kwargs):
                if "--distpath" not in args:
                    return
                bundle = Path(args[args.index("--distpath") + 1]) / "NodeBridge"
                self.assertIn("portable-builds", Path(args[args.index("--workpath") + 1]).parts)
                bundle.mkdir(parents=True, exist_ok=True)
                (bundle / "_internal").mkdir()
                (bundle / "_internal" / "runtime.dll").write_bytes(b"runtime")
                (bundle / "NodeBridge.exe").write_bytes(b"exe")
                _kwargs["stdout"].write("路径：西湖大学\\NodeBridge\n".encode("utf-8"))
                self.assertEqual(_kwargs["env"]["PYTHONIOENCODING"], "utf-8")
                self.assertEqual(_kwargs["stderr"], subprocess.STDOUT)

            with patch.object(build_portable, "ROOT", root), \
                 patch.object(build_portable.subprocess, "run", side_effect=fake_build):
                build_portable.main()

            self.assertEqual((data / "sites.json").read_text(encoding="utf-8"), "private")
            self.assertIn("路径：西湖大学", (root / "build" / "build_portable_latest.log").read_text(encoding="utf-8"))
            self.assertEqual({p.name for p in (root / "dist").iterdir()}, {"NodeBridge", "NodeBridge-portable.zip"})
            with zipfile.ZipFile(root / "dist" / "NodeBridge-portable.zip") as archive:
                self.assertIn("NodeBridge/NodeBridge.exe", archive.namelist())
                self.assertNotIn("NodeBridge/data/sites.json", archive.namelist())
                for name in archive.namelist():
                    self.assertEqual(archive.read(name), (root / "dist" / name).read_bytes())

    def test_failed_zip_swap_rolls_back_program_and_preserves_profile(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            live = root / "dist" / "NodeBridge"
            stage = root / "stage" / "NodeBridge"
            for path, version in ((live, "old"), (stage, "new")):
                (path / "_internal").mkdir(parents=True)
                for name in ("NodeBridge.exe", "LICENSE", "_internal/runtime.dll"):
                    (path / name).write_bytes(version.encode())
            (live / "data").mkdir()
            (live / "data/settings.ini").write_bytes(b"settings")
            with self.assertRaises(FileNotFoundError):
                build_portable.install(stage, live.parent, root / "missing.zip")
            for name in ("NodeBridge.exe", "LICENSE", "_internal/runtime.dll"):
                self.assertEqual((live / name).read_bytes(), b"old")
            self.assertEqual((live / "data/settings.ini").read_bytes(), b"settings")

    def test_build_failure_restores_data(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            data = root / "dist" / "NodeBridge" / "data"
            data.mkdir(parents=True)
            (data / "sites.json").write_text("private", encoding="utf-8")
            with patch.object(build_portable, "ROOT", root), \
                 patch.object(build_portable.subprocess, "run", side_effect=subprocess.CalledProcessError(1, "build")):
                with self.assertRaises(subprocess.CalledProcessError):
                    build_portable.main()
            self.assertEqual((data / "sites.json").read_text(encoding="utf-8"), "private")
