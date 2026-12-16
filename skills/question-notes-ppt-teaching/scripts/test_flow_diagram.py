"""从绘图节点与有向边复算输出，检查题意、布局和真正导出的文件。"""

from fractions import Fraction
from pathlib import Path
import re
import tempfile
import unittest

import numpy as np
from PIL import Image

from flow_diagram import Flow, direct, fft, blocks


def response(graph, delays, values):
    # 对每条箭头写入目标节点的线性方程，独立检查两条传输路径与反馈方向。
    idx = {key: i for i, key in enumerate(graph.nodes)}
    matrix = np.identity(len(idx), complex)
    rhs = np.zeros(len(idx), complex)
    for src, dst, _, _ in graph.edges:
        matrix[idx[dst], idx[src]] -= values.get(dst, delays if dst.startswith("d") else 1)
    rhs[idx["x"]] = 1
    return np.linalg.solve(matrix, rhs)[idx["y"]]


class ChartTests(unittest.TestCase):
    def checked(self, chart):
        self.addCleanup(chart.close)
        chart.validate()
        return chart

    def test_filters_from_actual_graph(self):
        for b, a in [([1, 2, 3], [1, -.5, .2]), ([1, 0, 2, -2], [2, 1]),
                     ([1], [3, .5, -1]), ([1, 2, 3, 2, 1], [1]), ([.3], [.1])]:
            for form in (1, 2):
                with self.subTest(b=b, a=a, form=form):
                    chart = self.checked(direct(b, a, form))
                    coeff = {k: float(Fraction(t.get_text().strip("$")))
                             for k, t in chart.texts if re.fullmatch(r"[ab]\d+", k)}
                    delays = len([k for k in chart.nodes if k.startswith("d")])
                    self.assertEqual(delays, len(a)+len(b)-2 if form == 1 else max(len(a), len(b))-1)
                    for x in (.27, .1-.2j, -.6j):
                        expected = np.polynomial.polynomial.polyval(x, b)/np.polynomial.polynomial.polyval(x, a)
                        self.assertAlmostEqual(response(chart, x, coeff), expected)

    def test_fft_from_visible_labels_and_connections(self):
        for n in (2, 4, 8):
            data = np.arange(n, dtype=complex)**2 + 1j*np.arange(n)
            for mode in ("dit", "dif"):
                chart = self.checked(fft(n, mode))
                labels = {k: t.get_text() for k, t in chart.texts}
                results = np.zeros(n, complex)
                values = {}
                for node in chart.nodes:
                    if node.startswith("in"):
                        values[node] = data[int(re.search(r"\d+", labels[node])[0])]
                for _ in chart.nodes:
                    for node in chart.nodes:
                        if node in values:
                            continue
                        src = [s for s, d, _, _ in chart.edges if d == node]
                        if not src or any(s not in values for s in src):
                            continue
                        if labels.get(node) == "$-$":
                            upper, lower = sorted(src, key=lambda k: chart.nodes[k].y)
                            values[node] = values[upper] - values[lower]
                        elif node.startswith("w"):
                            total, power = map(int, re.findall(r"\d+", labels[node]))
                            values[node] = values[src[0]] * np.exp(-2j*np.pi*power/total)
                        else:
                            values[node] = sum(values[k] for k in src)
                for i in range(n):
                    key = f"out{i}"
                    results[int(re.search(r"\d+", labels[key])[0])] = values[key]
                np.testing.assert_allclose(results, np.fft.fft(data), atol=1e-10)

    def test_cascade_and_parallel(self):
        for n in (2, 3, 6, 8):
            labels = ["模块"]*n
            values = {f"h{i}": i+1 for i in range(n)}
            for parallel in (True, False):
                graph = self.checked(blocks(labels, parallel))
                expected = sum(values.values()) if parallel else np.prod(list(values.values()))
                self.assertAlmostEqual(response(graph, 1, values), expected)

    def test_invalid_layout_and_parameters(self):
        graph = Flow(8, 3, "检验")
        self.addCleanup(graph.close)
        graph.dot("左", 1, 2)
        graph.dot("右", 7, 2)
        graph.node("中", 4, 2, "阻挡")
        graph.wire("左", "右")
        with self.assertRaises(ValueError):
            graph.validate()
        with self.assertRaises(ValueError):
            direct([1], [0, 1])
        with self.assertRaises(ValueError):
            fft(6)
        with self.assertRaises(ValueError):
            direct([1, float("inf")])

    def test_real_png_and_svg_no_overwrite(self):
        with tempfile.TemporaryDirectory() as work:
            graph = self.checked(blocks(["编码器", "调制器", "信道", "解调器", "译码器"], title="通信系统"))
            png = Path(work)/"结构.png"
            svg = png.with_suffix(".svg")
            graph.save(png)
            graph.save(svg)
            with Image.open(png) as image:
                image.verify()
            self.assertIn("<svg", svg.read_text(encoding="utf-8"))
            with self.assertRaises(FileExistsError):
                graph.save(png)


if __name__ == "__main__":
    unittest.main()
