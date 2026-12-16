"""绘制离散系统信号流图、框图与基 2 蝶形图。端点按节点外形计算。"""

from dataclasses import dataclass
from math import hypot, isfinite
from pathlib import Path
import argparse
import sys

import matplotlib
matplotlib.use("Agg")
from matplotlib import pyplot as plt
from matplotlib.patches import Circle, FancyBboxPatch, FancyArrowPatch
from matplotlib.path import Path as PlotPath
from matplotlib.transforms import Bbox


INK = "#172e46"
BLUE = "#165d93"
RED = "#b34520"
TEAL = "#087368"
PALE = "#edf6ff"


@dataclass(frozen=True)
class Node:
    x: float
    y: float
    w: float
    h: float
    shape: str

    @property
    def box(self):
        return Bbox.from_bounds(self.x - self.w / 2, self.y - self.h / 2, self.w, self.h)

    def port(self, toward):
        dx, dy = toward.x - self.x, toward.y - self.y
        d = hypot(dx, dy)
        if not d:
            raise ValueError("两个端点重合")
        if self.shape in ("dot", "sum"):
            t = self.w / (2 * d)
        else:
            t = 0.5 / max(abs(dx) / self.w, abs(dy) / self.h)
        return self.x + t * dx, self.y + t * dy


class Flow:
    """所有形状、方向与检查均引用同一份节点数据。"""

    def __init__(self, width, height, title, note=""):
        self.nodes, self.edges, self.texts = {}, [], []
        self.width = width
        self.height = height
        self.fig = plt.figure(figsize=(width * .76, height * .76), dpi=152, facecolor="white")
        self.ax = self.fig.add_axes((0, 0, 1, 1), xlim=(0, width), ylim=(height, 0))
        self.ax.set_aspect("equal")
        self.ax.axis("off")
        self.text("标题", .28, .43, title, 15, INK, left=True, bold=True)
        if note:
            self.text("注解", .28, height - .34, note, 10.4, INK, left=True)

    def text(self, key, x, y, value, size, color, left=False, bold=False):
        t = self.ax.text(x, y, value, fontsize=size, ha="left" if left else "center",
                         va="center", color=color, zorder=5, weight="bold" if bold else "normal",
                         fontfamily=["Microsoft YaHei", "DejaVu Sans"])
        self.texts.append((key, t))

    def node(self, key, x, y, value="", shape="box", w=1.0, h=.55, color=BLUE, size=12):
        if key in self.nodes:
            raise ValueError("节点重复：" + key)
        if shape == "dot":
            w = h = .115
        elif shape == "sum":
            w = h = .46
        if shape not in ("dot", "sum", "box", "label"):
            raise ValueError("未识别的节点形状")
        node = Node(x, y, w, h, shape)
        self.nodes[key] = node
        if shape == "box":
            face = "#fff2ea" if color == RED else ("#eaf7f3" if color == TEAL else PALE)
            self.ax.add_patch(FancyBboxPatch((x-w/2, y-h/2), w, h,
                              boxstyle="round,pad=0,rounding_size=0.07",
                              fc=face, ec=color, lw=1.3, zorder=3))
        elif shape in ("dot", "sum"):
            self.ax.add_patch(Circle((x, y), w/2, ec=color,
                                     fc=color if shape == "dot" else "white", lw=1.35, zorder=3))
        if value:
            self.text(key, x, y, value, size, color)
        return key

    def dot(self, key, x, y):
        return self.node(key, x, y, shape="dot", color=INK)

    def summer(self, key, x, y):
        return self.node(key, x, y, "$+$", "sum", color=INK, size=14)

    def wire(self, *names, color=INK, arrow=True):
        for src, dst in zip(names, names[1:]):
            a, b = self.nodes[src], self.nodes[dst]
            p, q = a.port(b), b.port(a)
            if (q[0]-p[0])*(b.x-a.x)+(q[1]-p[1])*(b.y-a.y) <= 0:
                raise ValueError("连线没有可用长度：" + src + " → " + dst)
            # 短引线只画导线，防止箭头侵入相邻元件。
            length = hypot(q[0]-p[0], q[1]-p[1])
            head = arrow and length > .085
            self.ax.add_patch(FancyArrowPatch(p, q, arrowstyle="-|>" if head else "-",
                              shrinkA=0, shrinkB=0, color=color, lw=1.22, mutation_scale=min(10, 68*length),
                              capstyle="butt", zorder=1))
            self.edges.append((src, dst, p, q))

    def validate(self):
        self.fig.canvas.draw()
        renderer = self.fig.canvas.get_renderer()
        boxes = {k: n.box for k, n in self.nodes.items()}
        for name, text in self.texts:
            box = text.get_window_extent(renderer).transformed(self.ax.transData.inverted())
            box = Bbox.from_extents(box.xmin, box.ymin, box.xmax, box.ymax)
            if name in boxes:
                bounds = boxes[name].padded(.008)
                if not (bounds.contains(box.xmin, box.ymin) and bounds.contains(box.xmax, box.ymax)):
                    raise ValueError("文字超出节点，请扩大图形或缩短标签：" + name)
            else:
                boxes[name] = box
        frame = Bbox.from_bounds(0, 0, self.width, self.height)
        previous = {}
        for name, bb in boxes.items():
            if not (frame.contains(bb.xmin, bb.ymin) and frame.contains(bb.xmax, bb.ymax)):
                raise ValueError("图形超出画布：" + name)
            for other, earlier in previous.items():
                if bb.overlaps(earlier):
                    raise ValueError("图形或文字相互覆盖：" + name + "、" + other)
            previous[name] = bb
        for src, dst, p, q in self.edges:
            for name, bb in boxes.items():
                if name not in (src, dst) and PlotPath([p, q]).intersects_bbox(bb, filled=False):
                    raise ValueError(f"导线 {src} → {dst} 穿过 {name}")

    def save(self, target):
        self.validate()
        path = Path(target)
        ext = path.suffix.lower().lstrip(".")
        if ext not in ("png", "svg"):
            raise ValueError("只支持 .png 或 .svg")
        path.parent.mkdir(exist_ok=True, parents=True)
        with matplotlib.rc_context({"svg.fonttype": "path"}), path.open("xb") as f:
            self.fig.savefig(f, format=ext)

    def close(self):
        plt.close(self.fig)


def gain(v):
    if not isfinite(v):
        raise ValueError("系数必须是有限实数")
    label = str(int(v)) if v == int(v) else str(v)
    if len(label) > 8:
        from fractions import Fraction
        ratio = Fraction(v).limit_denominator(10000)
        if float(ratio) == v:
            label = str(ratio)
    return "$" + label + "$"


def direct(b, a=(1,), form=1):
    """按分母首项归一化。反馈实际增益为负的分母系数。"""
    if not b or not a or not a[0] or form not in (1, 2):
        raise ValueError("请给出分子、首项非零的分母以及直接型 1 或 2")
    if not all(isfinite(x) for x in [*b, *a]):
        raise ValueError("系数必须是有限实数")
    order = max(len(a), len(b)) - 1
    if order > 8:
        raise ValueError("高阶结构请分节展示，每图最多八阶")
    # 小数归一化使用十进制分数，防止 0.3/0.1 等产生浮点尾差。
    from fractions import Fraction
    scale = Fraction(str(a[0]))
    ff = [float(Fraction(str(x))/scale) for x in b]
    fb = [float(-Fraction(str(x))/scale) for x in a[1:]]
    if len(a) == 1:
        return fir(ff)
    one = form == 1
    title = "IIR 直接Ⅰ型" if one else "IIR 直接Ⅱ型（典范型）"
    chart = Flow(11.2, 2.65 + order*1.95, title, "蓝框为前馈增益，橙框为带符号的反馈增益。绿色框表示一个采样周期的延迟。")
    left, mid, right = 1.65, 5.6, 9.55
    top = 1.47
    chart.node("x", .69, top, "$x(n)$", "label", color=INK)
    chart.node("y", 10.51, top, "$y(n)$", "label", color=INK)
    for j in range(order + 1):
        y = top + j*1.95
        if one:
            if j < len(ff):
                chart.dot(f"x{j}", left, y)
            if j <= len(fb):
                chart.dot(f"y{j}", right, y)
            combine = int(j < len(ff)) + int(0 < j <= len(fb)) + int(j < order)
            (chart.summer if combine > 1 else chart.dot)(f"s{j}", mid, y)
            if j:
                chart.wire(f"s{j}", f"s{j-1}")
            if j < len(ff):
                chart.node(f"b{j}", (left+mid)/2, y, gain(ff[j]), w=1.54)
                chart.wire(f"x{j}", f"b{j}", f"s{j}", color=BLUE)
            if 0 < j <= len(fb):
                chart.node(f"a{j}", (right+mid)/2, y, gain(fb[j-1]), w=1.54, color=RED)
                chart.wire(f"y{j}", f"a{j}", f"s{j}", color=RED)
            delays = [("x", left, len(ff)-1), ("y", right, len(fb))]
        else:
            chart.dot(f"w{j}", mid, y)
            if j <= len(fb):
                (chart.summer if j < len(fb) else chart.dot)(f"l{j}", left, y)
                if j:
                    chart.node(f"a{j}", (left+mid)/2, y, gain(fb[j-1]), w=1.54, color=RED)
                    chart.wire(f"w{j}", f"a{j}", f"l{j}", f"l{j-1}", color=RED)
            if j < len(ff):
                (chart.summer if j < len(ff)-1 else chart.dot)(f"r{j}", right, y)
                chart.node(f"b{j}", (right+mid)/2, y, gain(ff[j]), w=1.54)
                chart.wire(f"w{j}", f"b{j}", f"r{j}", color=BLUE)
                if j:
                    chart.wire(f"r{j}", f"r{j-1}", color=BLUE)
            delays = [("w", mid, order)]
        for key, col, last in delays:
            if 0 < j <= last:
                chart.node(f"d{key}{j}", col, y-.975, "$z^{-1}$", w=1.1, h=.6, color=TEAL)
                chart.wire(f"{key}{j-1}", f"d{key}{j}", f"{key}{j}")
    if one:
        chart.wire("x", "x0")
        chart.wire("s0", "y0", "y")
    else:
        chart.wire("x", "l0", "w0")
        chart.wire("r0", "y")
        chart.text("状态", mid, top-.37, "$w(n)$", 12, INK)
    return chart


def fir(b):
    if not 1 <= len(b) <= 9:
        raise ValueError("请按至多九个抽头分图")
    width = max(6.2, 3.1 + (len(b)-1)*2.05)
    chart = Flow(width, 5.2, "FIR 直接型", "上行逐次延迟，各抽头乘以对应系数后在下行相加。")
    chart.node("x", .65, 1.4, "$x(n)$", "label", color=INK)
    chart.node("y", width-.65, 4.02, "$y(n)$", "label", color=INK)
    for j, coeff in enumerate(b):
        x = 1.55 + j*2.05
        chart.dot(f"x{j}", x, 1.4)
        chart.node(f"b{j}", x, 2.68, gain(coeff), w=1.5)
        (chart.summer if j else chart.dot)(f"s{j}", x, 4.02)
        chart.wire(f"x{j}", f"b{j}", f"s{j}", color=BLUE)
        if j:
            chart.node(f"d{j}", x-1.025, 1.4, "$z^{-1}$", color=TEAL, h=.62)
            chart.wire(f"x{j-1}", f"d{j}", f"x{j}")
            chart.wire(f"s{j-1}", f"s{j}")
    chart.wire("x", "x0")
    chart.wire(f"s{len(b)-1}", "y")
    return chart


def blocks(labels, parallel=False, title="", start="$x(n)$", end="$y(n)$"):
    if not 1 <= len(labels) <= 8 or (parallel and len(labels) < 2):
        raise ValueError("串联用 1～8 个模块，并联用 2～8 个模块")
    n = len(labels)
    width = 9 if parallel else max(5.5, 2.65 + 2.34*n)
    height = 2.4 + (n-1)*1.4 if parallel else 2.55
    chart = Flow(width, height, title or ("并联型" if parallel else "串联型"))
    y = 1.48 + (n-1)*.7 if parallel else 1.48
    chart.node("x", .66, y, start, "label", w=1.16, color=INK)
    chart.node("y", width-.66, y, end, "label", w=1.16, color=INK)
    if not parallel:
        prev = "x"
        for i, label in enumerate(labels):
            key = chart.node(f"h{i}", width/2 + (i-(n-1)/2)*2.34, y, label, w=1.84, h=.8)
            chart.wire(prev, key)
            prev = key
        chart.wire(prev, "y")
    else:
        chart.dot("分接", 1.94, y)
        chart.summer("求和", width-1.94, y)
        chart.wire("x", "分接")
        chart.wire("求和", "y")
        # 总线从中间向两端分接，输出由两端向中间求和，避免斜线穿过相邻模块。
        for i, label in enumerate(labels):
            row = 1.48 + 1.4*i
            chart.node(f"h{i}", width/2, row, label, w=2.18, h=.76)
            if 2*i == n-1:
                chart.wire("分接", f"h{i}", "求和", color=BLUE)
                continue
            chart.dot(f"p{i}", 1.94, row)
            (chart.dot if i in (0, n-1) else chart.summer)(f"s{i}", width-1.94, row)
            chart.wire(f"p{i}", f"h{i}", f"s{i}", color=BLUE)
        for i in range(n//2):
            for j, step in [(i, 1), (n-1-i, -1)]:
                near = i+1 == n//2
                chart.wire("分接" if near else f"p{j+step}", f"p{j}")
                chart.wire(f"s{j}", "求和" if near else f"s{j+step}")
    return chart


def pairs(n, stage, mode):
    """行号从 0 开始，旋转因子统一写成总点数的幂。"""
    levels = n.bit_length() - 1
    if n not in (2, 4, 8) or mode not in ("dit", "dif") or not 0 <= stage < levels:
        raise ValueError("单图支持基 2 的 2、4、8 点 DIT 或 DIF")
    step = 1 << (stage if mode == "dit" else levels-1-stage)
    for base in range(0, n, 2*step):
        for offset in range(step):
            yield base+offset, base+offset+step, offset*n//(2*step)


def reverse_bits(i, levels):
    return int(f"{i:0{levels}b}"[::-1], 2)


def fft(n, mode="dit"):
    if n not in (2, 4, 8) or mode not in ("dit", "dif"):
        raise ValueError("单图支持基 2 的 2、4、8 点 DIT 或 DIF")
    levels = n.bit_length() - 1
    dit = mode == "dit"
    width = 3.25 + 3.61*levels
    title = f"{n} 点 FFT  ·  " + ("时间抽取（DIT）" if dit else "频率抽取（DIF）")
    chart = Flow(width, 3.18 + (n-1)*.98, title, "减号表示上路减下路，橙色框为乘法。交叉无点处不相连。")
    def y(i):
        return 1.94 + i*.98
    for i in range(n):
        rev = reverse_bits(i, levels)
        chart.node(f"in{i}", .61, y(i), f"$x({rev if dit else i})$", "label", color=INK)
        chart.node(f"out{i}", width-.61, y(i), f"$X({i if dit else rev})$", "label", color=INK)
    prev = [f"in{i}" for i in range(n)]
    for stage in range(levels):
        base = 1.63 + 3.61*stage
        chart.text(f"第{stage}级", base+1.52, 1.07, f"第 {stage+1} 级", 11, BLUE)
        for upper, lower, power in pairs(n, stage, mode):
            a, b = [], []
            # 时域抽取先旋转下路再加减，频域抽取先加减再旋转差路。
            for row in (upper, lower):
                x = base + (1.2 if dit else 0)
                idx = f"{stage}_{row}"
                a.append(chart.dot("u"+idx, x, y(row)))
                sign = "$+$" if row == upper else "$-$"
                b.append(chart.node("s"+idx, x+1.72, y(row), sign, "sum", color=INK, size=13))
                if row == lower:
                    label = f"$W_{n}^{power}$"
                    w = chart.node("w"+idx, base+(.48 if dit else 2.61), y(row),
                                   label, color=RED, w=.93, h=.62, size=11)
                    if dit:
                        chart.wire(prev[row], w, a[-1])
                    else:
                        chart.wire(prev[row], a[-1])
                        chart.wire(b[-1], w)
                else:
                    chart.wire(prev[row], a[-1])
                prev[row] = w if row == lower and not dit else b[-1]
            for i in range(2):
                chart.wire(a[i], b[i])
                chart.wire(a[i], b[1-i], color=BLUE)
    for i, last in enumerate(prev):
        chart.wire(last, f"out{i}")
    return chart


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", required=True, help="会话可视化目录内新的 PNG 或 SVG")
    group = parser.add_mutually_exclusive_group(required=True)
    group.add_argument("--b", type=float, nargs="+", help="分子，按延迟递增")
    group.add_argument("--blocks", nargs="+", help="按顺序给出模块名")
    group.add_argument("--fft", type=int, help="基 2 点数")
    parser.add_argument("--a", type=float, nargs="+", help="分母，含首项及原符号")
    parser.add_argument("--form", type=int, choices=(1, 2), help="IIR 直接型")
    parser.add_argument("--parallel", action="store_true", help="并联后求和")
    parser.add_argument("--title", help="框图标题")
    parser.add_argument("--start", help="输入标签")
    parser.add_argument("--end", help="输出标签")
    parser.add_argument("--mode", choices=("dit", "dif"), help="时间或频率抽取")
    args = parser.parse_args()
    if ((args.mode and args.fft is None) or ((args.a or args.form) and not args.b)
            or ((args.title or args.parallel or args.start or args.end) and not args.blocks)):
        parser.error("请按图种选择参数，不要混用")
    if args.b:
        chart = direct(args.b, args.a or [1], args.form or 1)
    elif args.blocks:
        chart = blocks(args.blocks, args.parallel, args.title, args.start or "$x(n)$", args.end or "$y(n)$")
    else:
        chart = fft(args.fft, args.mode or "dit")
    try:
        chart.save(args.out)
        print(Path(args.out).resolve().as_posix())
    finally:
        chart.close()


if __name__ == "__main__":
    try:
        main()
    except (OSError, ValueError) as exc:
        sys.exit("未导出：" + str(exc)[:180])
