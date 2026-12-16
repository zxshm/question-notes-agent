"""用缩放、遮挡和错误公式验证绘图辅助工具。"""

import tempfile
from pathlib import Path
import unittest

from anchored_diagram import AnchoredDiagram


class DiagramTests(unittest.TestCase):
    def setUp(self):
        self.diagram = AnchoredDiagram((-1, 3), (-1, 2))

    def tearDown(self):
        self.diagram.close()

    def test_endpoints_share_nodes_after_resize(self):
        d = self.diagram
        d.node("A", (0, 0), "A", offset=(8, -18))
        d.node("B", (2, 1), "B")
        line = d.connect("A", "B")
        for size in ((8, 5), (5, 4)):
            d.fig.set_size_inches(*size)
            d.validate_layout()
            actual = line.get_transform().transform(line.get_xydata())
            expected = d.ax.transData.transform([d.nodes["A"], d.nodes["B"]])
            self.assertTrue((actual == expected).all())

    def test_overlap_and_wire_crossing_are_rejected(self):
        d = self.diagram
        d.node("A", (0, 0), "挡住节点", offset=(0, 0))
        with self.assertRaisesRegex(ValueError, "遮住节点"):
            d.validate_layout()
        d.texts[0].set_position((0, 20))
        d.node("B", (-.5, .5))
        d.node("C", (2, .5))
        d.connect("B", "C")
        # 标签固定在该线的数据高度，故可重复检验相交。
        d.texts[0].xy = (0, .5)
        d.texts[0].set_position((0, 0))
        with self.assertRaisesRegex(ValueError, "与连线相交"):
            d.validate_layout()

    def test_invalid_formula_is_rejected_before_export(self):
        d = self.diagram
        d.formula(r"\frac{1}{")
        with tempfile.TemporaryDirectory() as tmp:
            target = Path(tmp) / "失败.png"
            with self.assertRaises(ValueError):
                d.save(target)
            self.assertFalse(target.exists())

    def test_fraction_subscript_and_power_render(self):
        d = self.diagram
        d.formula(r"H(z)=\frac{1}{1-bz^{-1}},\quad x_{n+1}=a^{n+1}")
        with tempfile.TemporaryDirectory() as tmp:
            for suffix in ("png", "svg"):
                target = Path(tmp) / ("公式." + suffix)
                d.save(target)
                self.assertGreater(target.stat().st_size, 1000)


if __name__ == "__main__":
    unittest.main()
