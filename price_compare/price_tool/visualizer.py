"""数据可视化模块（CLI 端 matplotlib 图表）

生成：
1. 各平台均价对比柱状图
2. 价格区间分布直方图
3. 价格趋势折线图
4. 性价比推荐散点图
"""
from __future__ import annotations

import logging
import os
from typing import List

import matplotlib
matplotlib.use("Agg")  # 非交互后端，适合服务端生成图片
import matplotlib.pyplot as plt

from .models import AnalysisReport

logger = logging.getLogger(__name__)

# 中文字体回退
for _font in ["PingFang SC", "Microsoft YaHei", "WenQuanYi Micro Hei", "Noto Sans CJK SC", "SimHei", "Arial Unicode MS"]:
    try:
        from matplotlib.font_manager import FontProperties
        fp = FontProperties(family=_font)
        if fp.get_name() != _font:
            continue
        plt.rcParams["font.sans-serif"] = [_font]
        break
    except Exception:  # noqa: BLE001
        continue
plt.rcParams["axes.unicode_minus"] = False

PLATFORM_COLORS = {
    "jd": "#e1251b",
    "taobao": "#ff6a00",
    "pdd": "#e02e24",
}


class Visualizer:
    """生成静态分析图表"""

    def render_all(self, report: AnalysisReport, output_dir: str = "charts") -> List[str]:
        os.makedirs(output_dir, exist_ok=True)
        paths = []
        paths.append(self._platform_chart(report, output_dir))
        paths.append(self._distribution_chart(report, output_dir))
        paths.append(self._trend_chart(report, output_dir))
        paths.append(self._scatter_chart(report, output_dir))
        logger.info("图表已生成至 %s", output_dir)
        return paths

    def _platform_chart(self, report: AnalysisReport, out: str) -> str:
        stats = report.platform_stats
        if not stats:
            return ""
        fig, ax = plt.subplots(figsize=(8, 4.5), dpi=130)
        names = [s["display_name"] for s in stats]
        avgs = [s["avg_price"] for s in stats]
        mins = [s["min_price"] for s in stats]
        colors = [PLATFORM_COLORS.get(s["platform"], "#4a90d9") for s in stats]
        x = range(len(names))
        ax.bar(x, avgs, color=colors, alpha=0.85, label="均价")
        ax.plot(x, mins, "o--", color="#333", ms=6, label="最低价")
        ax.set_xticks(list(x))
        ax.set_xticklabels(names)
        ax.set_ylabel("价格 (元)")
        ax.set_title(f"各平台价格对比 — 「{report.keyword}」")
        ax.legend()
        for i, v in enumerate(avgs):
            ax.text(i, v + 1, f"¥{v}", ha="center", fontsize=9)
        fig.tight_layout()
        path = os.path.join(out, "platform_compare.png")
        fig.savefig(path)
        plt.close(fig)
        return path

    def _distribution_chart(self, report: AnalysisReport, out: str) -> str:
        dist = report.price_distribution
        if not dist:
            return ""
        fig, ax = plt.subplots(figsize=(8, 4.5), dpi=130)
        labels = [d["label"] for d in dist]
        counts = [d["count"] for d in dist]
        ax.bar(labels, counts, color="#4a90d9", alpha=0.8)
        ax.set_ylabel("商品数量")
        ax.set_title(f"价格区间分布 — 「{report.keyword}」")
        plt.setp(ax.get_xticklabels(), rotation=20, ha="right")
        for i, c in enumerate(counts):
            ax.text(i, c + 0.1, str(c), ha="center", fontsize=9)
        fig.tight_layout()
        path = os.path.join(out, "price_distribution.png")
        fig.savefig(path)
        plt.close(fig)
        return path

    def _trend_chart(self, report: AnalysisReport, out: str) -> str:
        points = report.trend_points
        if not points:
            return ""
        fig, ax = plt.subplots(figsize=(8, 4.5), dpi=130)
        labels = [pt["label"] for pt in points]
        prices = [pt["avg_price"] for pt in points]
        ax.plot(labels, prices, "o-", color="#e1251b", lw=2, ms=7)
        ax.fill_between(range(len(prices)), prices, alpha=0.12, color="#e1251b")
        ax.set_ylabel("档位均价 (元)")
        ax.set_title(f"价格档位趋势 — 「{report.keyword}」")
        for i, v in enumerate(prices):
            ax.text(i, v + max(prices) * 0.02, f"¥{v}", ha="center", fontsize=9)
        fig.tight_layout()
        path = os.path.join(out, "price_trend.png")
        fig.savefig(path)
        plt.close(fig)
        return path

    def _scatter_chart(self, report: AnalysisReport, out: str) -> str:
        prods = report.products
        if not prods:
            return ""
        fig, ax = plt.subplots(figsize=(8, 4.5), dpi=130)
        for p in prods:
            color = PLATFORM_COLORS.get(p.platform, "#888")
            marker = "*" if p.is_recommended else "o"
            size = 120 if p.is_recommended else 40
            ax.scatter(p.price, p.value_score, c=color, s=size, marker=marker, alpha=0.75, edgecolors="white", linewidths=0.5)
        ax.set_xlabel("价格 (元)")
        ax.set_ylabel("性价比得分")
        ax.set_title(f"性价比分布 (★=推荐) — 「{report.keyword}」")
        # 图例
        for plat, color in PLATFORM_COLORS.items():
            display = {"jd": "京东", "taobao": "淘宝", "pdd": "拼多多"}.get(plat, plat)
            ax.scatter([], [], c=color, label=display)
        ax.legend(loc="upper right")
        fig.tight_layout()
        path = os.path.join(out, "value_scatter.png")
        fig.savefig(path)
        plt.close(fig)
        return path
