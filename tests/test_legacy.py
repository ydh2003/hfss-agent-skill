import json
import os
from pathlib import Path
import sys
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "hfss/scripts"))
import batch
import legacy_task


class LegacyTests(unittest.TestCase):
    def setUp(self):
        t = tempfile.TemporaryDirectory()
        self.addCleanup(t.cleanup)
        self.root = root = Path(t.name).resolve()
        self.path = root / "Model.aedt"
        self.path.write_bytes(b"$begin 'Desktop'\n Version(2021, 1)\n")
        (root / ".reviewed-copy").touch()
        self.launcher = root / "ansysedt"
        self.launcher.touch()
        (root / "ansysedt.exe").write_bytes(b"reviewed")
        (root / "product.info").write_text('AnsProductVersion="21.1"\n')
        env = patch.dict(os.environ, HFSS_LAUNCHER=str(self.launcher), HFSS_INSTALL=str(root))
        env.start()
        self.addCleanup(env.stop)
        self.args = SimpleNamespace(
            command="solve",
            project=self.path,
            run_dir=root / "out",
            pin_2021=batch.digest(root / "ansysedt.exe"),
            design="D",
            setup="S",
            cores=1,
            inventory_status=root / "inspected.json",
        )
        self.inv = dict(
            state="inspected",
            operation="inspect",
            process_exit=0,
            source=str(self.path),
            input_sha256=batch.digest(self.path),
            run_id="id",
            project="copied",
            argv=[str(self.launcher)],
            pin_2021=self.args.pin_2021,
            inventory=dict(
                run_id="id",
                project="copied",
                aedt="2021.1.0",
                design="D",
                designs=["D"],
                setups=["S"],
                sweeps={"S": ["Sweep"]},
            ),
        )
        self.args.inventory_status.write_text(json.dumps(self.inv))

    def test_unpinned_native_file_is_rejected_even_for_inspection(self):
        self.args.command = "inspect"
        self.args.inventory_status = None
        self.args.pin_2021 = None
        with self.assertRaisesRegex(ValueError, "never upgrade"):
            batch.batch(self.args)
        self.assertFalse(self.args.run_dir.exists())

    def test_single_scope_only(self):
        self.assertEqual(batch.check_2021(self.path, self.args), self.inv)
        for k, v in [
            ("aedt", "2024.1.0"),
            ("designs", ["D", "other"]),
            ("setups", ["S", "S2"]),
            ("sweeps", {"S": []}),
            ("run_id", "stale"),
        ]:
            self.args.inventory_status.write_text(
                json.dumps(dict(self.inv, inventory=dict(self.inv["inventory"], **{k: v})))
            )
            with self.subTest(key=k), patch.object(batch, "invoke") as call, self.assertRaises(ValueError):
                batch.batch(self.args)
            call.assert_not_called()
            self.assertFalse(self.args.run_dir.exists())

    def test_wrong_version_or_stale_source_before_staging(self):
        for header in (b"$begin 'Desktop' Version(2024, 1)", self.path.read_bytes() + b"edited"):
            self.path.write_bytes(header)
            with self.assertRaises(ValueError):
                batch.batch(self.args)
            self.assertFalse(self.args.run_dir.exists())
        (self.root / "ansysedt.exe").write_bytes(b"changed")
        with self.assertRaisesRegex(ValueError, "unqualified"):
            batch.batch(self.args)

    def test_reject_multiple_or_unbounded_targets(self):
        for name in ("*", "A;B", "D:Nominal:All", "../escape", "D,S", "S?", " S "):
            with self.assertRaises(ValueError):
                batch.require_name(name)

    def test_stale_value_and_wrong_gui_must_not_write(self):
        desk = Mock()
        desk.GetProcessID.return_value = 42
        desk.GetVersion.return_value = "2021.1.0"
        desk.GetExeDir.return_value = str(self.root)
        desk.GetProjectList.return_value = ["Model"]
        p = desk.GetActiveProject.return_value
        p.GetName.return_value = "Model"
        p.GetPath.return_value = str(self.root)
        d = p.GetActiveDesign.return_value
        d.GetName.return_value = "D"
        d.GetDesignType.return_value = "HFSS"
        d.GetVariables.return_value = ["length"]
        d.GetVariableValue.return_value = "1mm"
        req = dict(
            action="change",
            project=str(self.path),
            copy_dir=str(self.root),
            design="D",
            variable="length",
            expect="1mm",
            value="2mm",
            install=str(self.root),
            pid=42,
        )
        for edit in [dict(pid=41), dict(expect="0mm"), dict(design="d"), dict(variable="$length")]:
            with self.assertRaises(ValueError):
                legacy_task.run_legacy(desk, dict(req, **edit))
        desk.GetProjectList.return_value = []
        self.path.write_bytes(b"$begin 'Desktop' Version(2020, 2)")
        with self.assertRaisesRegex(ValueError, "not a native"):
            legacy_task.run_legacy(desk, dict(req, action="open"))
        desk.OpenProject.assert_not_called()
        d.ChangeProperty.assert_not_called()
        p.Save.assert_not_called()
        desk.CloseProject.assert_not_called()
