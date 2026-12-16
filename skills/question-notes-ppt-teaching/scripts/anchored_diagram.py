"""用共享数据坐标绘制教学点线图，渲染后检查文字遮挡和公式解析。

适用于点线关系图；不代替标准电路符号库，也不验证数学结论。
"""

from pathlib import Path
import math

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.path import Path as PlotPath


class AnchoredDiagram:
    def __init__(self, xlim, ylim, size=(8, 5), dpi=160):
        plt.rcParams["font.sans-serif"] = ["Microsoft YaHei", "SimHei", "DejaVu Sans"]
        plt.rcParams["axes.unicode_minus"] = False
        plt.rcParams["svg.fonttype"] = "path"
        self.fig, self.ax = plt.subplots(figsize=size, dpi=dpi)
        self.fig.subplots_adjust(left=.12, right=.95, bottom=.15, top=.78)
        self.ax.set(xlim=xlim, ylim=ylim)
        self.ax.set_aspect("equal", adjustable="box")
        self.nodes = {}
        self.lines = []
        self.texts = []

    def node(self, name, xy, label=None, offset=(8, 10), color="#185abc"):
        if name in self.nodes:
            raise ValueError("节点名称重复：" + name)
        point = tuple(float(v) for v in xy)
        if len(point) != 2 or not all(math.isfinite(v) for v in point):
            raise ValueError("节点须为两个有限坐标：" + name)
        if not (self.ax.get_xlim()[0] <= point[0] <= self.ax.get_xlim()[1]
                and self.ax.get_ylim()[0] <= point[1] <= self.ax.get_ylim()[1]):
            raise ValueError("节点超出坐标范围：" + name)
        self.nodes[name] = point
        self.ax.plot(*point, "o", color=color, markersize=5, zorder=3)
        if label is not None:
            self.label(name, label, offset)
        return point

    def connect(self, *names, color="#536273", style="-"):
        if len(names) < 2:
            raise ValueError("连线至少需要两个节点")
        # 拐点也引用同一节点表，不另写屏幕像素或近似端点。
        points = [self.nodes[name] for name in names]
        line, = self.ax.plot(*zip(*points), color=color, linestyle=style, zorder=1)
        self.lines.append(line)
        return line

    def label(self, name, text, offset=(8, 10)):
        label = self.ax.annotate(
            text, xy=self.nodes[name], xycoords="data", xytext=offset,
            textcoords="offset points", fontsize=12, annotation_clip=False,
        )
        self.texts.append(label)
        return label

    def formula(self, latex, y=.9):
        # MathText 自己处理分式、上下标；不把原始 LaTeX 放进普通 SVG 文本。
        if "$" in latex:
            raise ValueError("公式参数只传公式体，不包含美元分隔符")
        text = self.fig.text(.5, y, "$" + latex + "$", ha="center", fontsize=16)
        self.texts.append(text)
        return text

    def validate_layout(self):
        # 必须完成字体排版后才能测量；公式语法错误在这里直接报错。
        self.fig.canvas.draw()
        renderer = self.fig.canvas.get_renderer()
        boxes = [text.get_window_extent(renderer).padded(2) for text in self.texts]
        errors = []
        canvas = self.fig.bbox
        points = self.ax.transData.transform(list(self.nodes.values())) if self.nodes else []
        for i, box in enumerate(boxes):
            if not (canvas.contains(box.x0, box.y0) and canvas.contains(box.x1, box.y1)):
                errors.append(f"文字 {i + 1} 超出画布")
            if any(box.overlaps(other) for other in boxes[:i]):
                errors.append(f"文字 {i + 1} 与其他文字重叠")
            if any(box.contains(*point) for point in points):
                errors.append(f"文字 {i + 1} 遮住节点")
            for line in self.lines:
                path = PlotPath(line.get_transform().transform(line.get_xydata()))
                if path.intersects_bbox(box, filled=False):
                    errors.append(f"文字 {i + 1} 与连线相交")
                    break
        if errors:
            raise ValueError("；".join(errors))

    def save(self, path):
        self.validate_layout()
        target = Path(path)
        if target.suffix.lower() not in (".png", ".svg"):
            raise ValueError("只支持 PNG 或 SVG")
        self.fig.savefig(target, dpi=self.fig.dpi)

    def close(self):
        plt.close(self.fig)
