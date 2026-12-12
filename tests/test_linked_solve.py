import json
import os
import sys
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "hfss" / "scripts"))
import batch


class LinkedSolution(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        root = Path(tmp.name).resolve()
        self.run = root / "run"
        self.src = self.run / "Tee.aedt"
        self.results = self.src.with_suffix(".aedtresults")
        self.matrix = self.results / "TeeModel.results" / "s"
        (root / "Tee.aedt").write_bytes(b"fixture")
        args = SimpleNamespace(
            command="solve",
            project=root / "Tee.aedt",
            run_dir=self.run,
            design="TeeModel",
            setup="Setup1",
            cores=1,
            auto_hpc=True,
            timeout=None,
        )

        def solve(argv, **kw):
            self.assertIn("-auto", argv)
            self.assertIn("list=localhost:-1:1:90%:0", argv)
            self.assertEqual(argv[-2], "TeeModel:Nominal:Setup1")
            self.matrix.parent.mkdir(parents=True)
            self.matrix.write_bytes(b"new")
            self.src.write_bytes(b"updated by AEDT")
            (self.run / "aedt.log").write_text(
                "Normal Completion\n"
                "[info] Project:Tee, Setup1 : [CONVERGE] Pass Number:  2;  Solved Elements: 483;  Max Mag. Delta S: 0.00829;\n"
                "[info] Project:Tee, Setup1 : [PROFILE] Adaptive Passes converged (time)\n"
                "[info] Project:Tee, Setup1 : [PROFILE] Secondary solver criterion is not converged (time)\n"
                "[info] Project:Tee, Setup2 : [PROFILE] Interpolating sweep converged (time)\n"
            )
            return SimpleNamespace(returncode=0)

        with (
            patch.dict(os.environ, HFSS_LAUNCHER=str(root / "launcher")),
            patch.object(batch.subprocess, "run", side_effect=solve),
        ):
            self.record = batch.batch(args)

    def test_scoped_evidence(self):
        data = batch.bind_solve(self.src, self.results, self.record)
        self.assertNotEqual(data["input_sha256"], data["solved_project_sha256"])
        self.assertIsNone(data["converged"])
        self.assertEqual(
            data["evidence"],
            dict(
                adaptive_messages=1,
                interpolating_messages=0,
                last_adaptive={"pass": 2, "max_delta_s": 0.00829},
            ),
        )

    def test_changed_artifact_or_wrong_scope(self):
        for path in (self.src, self.matrix, self.run / "aedt.log"):
            original = path.read_bytes()
            path.write_bytes(b"stale")
            with self.assertRaises(ValueError):
                batch.bind_solve(self.src, self.results, self.record)
            path.write_bytes(original)
        for key in ("design", "setup"):
            with self.assertRaises(ValueError):
                batch.bind_solve(self.src, self.results, dict(self.record, **{key: "wrong"}))

    def test_list_variations_requires_matching_inventory(self):
        args = SimpleNamespace(
            command="inspect",
            project=self.src,
            design="TeeModel",
            run_dir=self.run.parent / "list",
            with_results=True,
            timeout=None,
        )

        def inspect(argv, **kw):
            env = kw["env"]
            self.assertEqual(env["HFSS_BATCH_RESULTS"], "1")
            self.assertTrue((args.run_dir / "Tee.aedtresults" / "TeeModel.results" / "s").is_file())
            (args.run_dir / "aedt.log").write_text("done")
            data = dict(run_id=env["HFSS_BATCH_ID"], project=env["HFSS_BATCH_PROJECT"], design=args.design)
            (args.run_dir / "inventory.json").write_text(json.dumps(data))
            return SimpleNamespace(returncode=0)

        with (
            patch.dict(os.environ, HFSS_LAUNCHER=str(self.run / "launcher")),
            patch.object(batch.subprocess, "run", side_effect=inspect),
        ):
            with self.assertRaisesRegex(ValueError, "missing result inventory"):
                batch.batch(args)
