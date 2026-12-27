"""离线测试。只使用临时图像和伪模型，不下载权重。"""
import io
import os
import sys
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path
from unittest.mock import Mock, patch

import yaml
from PIL import Image

from scripts import train_obb as obb

BOX = "0 .45 .2 .65 .6 .55 .8 .35 .4"


class ObbTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.base = Path(tmp.name)
        self.src = self.dataset("train")
        self.out = self.base / "new"
        self.weights = self.base / "local.pt"
        self.weights.touch()
        self.args = [str(self.src), "--train", "--out", str(self.out), "--weights", str(self.weights)]
        self.model = Mock(task="obb")
        self.stub = Mock(YOLO=Mock(return_value=self.model))
        for context in (patch.dict(sys.modules, {"ultralytics": self.stub}), patch.dict(os.environ)):
            context.start()
            self.addCleanup(context.stop)

    def dataset(self, name):
        root = self.base / name
        (root / "images").mkdir(parents=True)
        (root / "labels").mkdir()
        for stem, text in (("object", BOX), ("background", "")):
            Image.new("RGB", (200, 100)).save(root / "images" / (stem + ".png"))
            (root / "labels" / (stem + ".txt")).write_text(text)
        (root / "data.yaml").write_text("names: {0: object}\nnc: 1\n")
        return root

    def test_check_only(self):
        obb.main([str(self.src)])
        self.stub.YOLO.assert_not_called()
        self.assertEqual(obb.inspect(self.src)[2], 1)
        (self.src / "labels/background.txt").unlink()
        with self.assertRaises(ValueError):
            obb.inspect(self.src)

    def test_box_geometry(self):
        for bad in ("0 .5 .5 .1 .2", "0 0 0 0 0 0 0 0 0", "0 0 0 1 1 0 1 1 0",
                    "0 0 0 1 0 .9 1 0 1", "1" + BOX[1:],
                    *(BOX.replace(".45", v) for v in ["-1", "nan", "inf", "1.1"])):
            with self.subTest(bad=bad), self.assertRaises(ValueError):
                obb.check_box(bad, (200, 100), 1)
        obb.check_box(BOX, (200, 100), 1)
        with self.assertRaises(ValueError):
            obb.check_box(BOX, (100, 100), 1)

    def test_demo_and_independent_validation(self):
        stdout = io.StringIO()
        with redirect_stdout(stdout):
            obb.main(self.args + ["--demo"])
        self.assertIn("自检", stdout.getvalue())
        self.assertEqual(yaml.safe_load((self.out / "data.yaml").read_text())["val"], "images/train")
        other = self.base / "other"
        obb.main(self.args + ["--out", str(other), "--val", str(self.dataset("val"))])
        self.assertTrue(self.model.train.call_args.kwargs["val"])
        self.assertEqual((other / "labels/val/object.txt").read_text(), BOX)
        self.assertEqual((other / "labels/train/background.txt").read_text(), "")
        self.assertEqual((self.src / "labels/object.txt").read_text(), BOX)

    def test_unsafe_parameters(self):
        for args in [[], ["--val", str(self.src)], ["--out", str(self.src / "child"), "--demo"],
                     ["--weights", "no-file.pt", "--demo"]]:
            with self.subTest(args=args), redirect_stderr(io.StringIO()), self.assertRaises(SystemExit):
                obb.main(self.args + args)
        self.stub.YOLO.assert_not_called()
        self.model.task = "detect"
        with redirect_stderr(io.StringIO()), self.assertRaises(SystemExit):
            obb.main(self.args + ["--demo"])
        self.model.train.assert_not_called()
        self.assertFalse(self.out.exists())


if __name__ == "__main__":
    unittest.main()
