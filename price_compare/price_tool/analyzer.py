"""数据分析模块

负责：排序、性价比评分、横向对比统计、价格分布与趋势。
"""
from __future__ import annotations

import math
import statistics
from typing import List

from .models import Product, AnalysisReport


class Analyzer:
    """商品分析与性价比推荐引擎"""

    def analyze(self, products: List[Product], keyword: str) -> AnalysisReport:
        if not products:
            return AnalysisReport(
                keyword=keyword,
                total_count=0,
                products=[],
                platform_stats=[],
                price_distribution=[],
                trend_points=[],
                recommendations=[],
            )

        # 价格升序排名
        products_sorted = sorted(products, key=lambda p: p.price)
        for i, p in enumerate(products_sorted):
            p.price_rank = i + 1

        # 性价比评分
        self._score_value(products_sorted)

        # 各平台统计
        platform_stats = self._platform_stats(products_sorted)

        # 价格区间分布
        price_dist = self._price_distribution(products_sorted)

        # 价格趋势（按价格升序的累计均价走势）
        trend = self._price_trend(products_sorted)

        # 推荐标注：性价比得分 top 30%（至少 1 个）
        recommendations = self._pick_recommendations(products_sorted)

        return AnalysisReport(
            keyword=keyword,
            total_count=len(products_sorted),
            products=products_sorted,
            platform_stats=platform_stats,
            price_distribution=price_dist,
            trend_points=trend,
            recommendations=recommendations,
        )

    # ------------------------------------------------------------------
    # 性价比评分模型
    # ------------------------------------------------------------------
    def _score_value(self, products: List[Product]) -> None:
        """综合性价比得分 = 价格分(40%) + 销量分(30%) + 店铺评分(30%)

        - 价格分：价格越低分越高（区间归一化）
        - 销量分：销量越高分越高（对数归一化）
        - 店铺评分：直接归一化到 0-100
        """
        if not products:
            return

        prices = [p.price for p in products]
        sales = [p.sales for p in products]
        ratings = [p.shop_rating for p in products]

        p_min, p_max = min(prices), max(prices)
        s_max = max(sales) if max(sales) > 0 else 1
        r_min, r_max = min(ratings), max(ratings)

        for p in products:
            # 价格分：越低越好
            price_score = 100.0 if p_max == p_min else 100 * (p_max - p.price) / (p_max - p_min)
            # 销量分：越高越好（对数压缩）
            sales_score = 100 * math.log1p(p.sales) / math.log1p(s_max) if s_max > 0 else 0
            # 店铺评分
            shop_score = 100.0 if r_max == r_min else 100 * (p.shop_rating - r_min) / (r_max - r_min)

            p.value_score = round(
                price_score * 0.40 + sales_score * 0.30 + shop_score * 0.30, 1
            )

    # ------------------------------------------------------------------
    # 横向对比统计
    # ------------------------------------------------------------------
    @staticmethod
    def _platform_stats(products: List[Product]) -> list[dict]:
        stats: dict[str, list] = {}
        for p in products:
            stats.setdefault(p.platform, []).append(p)

        result = []
        for platform, items in stats.items():
            prices = [it.price for it in items]
            result.append({
                "platform": platform,
                "display_name": {"jd": "京东", "taobao": "淘宝", "pdd": "拼多多"}.get(platform, platform),
                "count": len(items),
                "min_price": round(min(prices), 2),
                "max_price": round(max(prices), 2),
                "avg_price": round(statistics.mean(prices), 2),
                "median_price": round(statistics.median(prices), 2),
                "avg_rating": round(statistics.mean(it.shop_rating for it in items), 2),
                "total_sales": sum(it.sales for it in items),
            })
        # 按均价升序
        result.sort(key=lambda x: x["avg_price"])
        return result

    # ------------------------------------------------------------------
    # 价格区间分布
    # ------------------------------------------------------------------
    @staticmethod
    def _price_distribution(products: List[Product]) -> list[dict]:
        prices = [p.price for p in products]
        if not prices:
            return []
        p_min, p_max = min(prices), max(prices)
        if p_max == p_min:
            return [{"label": f"{p_min:.0f}元", "count": len(prices), "range": [p_min, p_max]}]

        bins = 6
        step = (p_max - p_min) / bins
        dist = []
        for i in range(bins):
            lo = p_min + i * step
            hi = lo + step if i < bins - 1 else p_max + 0.01
            count = sum(1 for pr in prices if lo <= pr < hi)
            dist.append({
                "label": f"{lo:.0f}-{hi:.0f}元",
                "count": count,
                "range": [round(lo, 2), round(hi, 2)],
            })
        return dist

    # ------------------------------------------------------------------
    # 价格趋势（模拟时间序列：按价格升序的滑动均价）
    # ------------------------------------------------------------------
    @staticmethod
    def _price_trend(products: List[Product]) -> list[dict]:
        """生成价格趋势点序列

        将商品按价格升序排列，取每 3 个商品为一组的均价，
        模拟"不同价位档位"的市场均价走势。
        """
        sorted_products = sorted(products, key=lambda p: p.price)
        points = []
        window = max(3, len(sorted_products) // 8)
        for i in range(0, len(sorted_products), window):
            chunk = sorted_products[i:i + window]
            if not chunk:
                continue
            avg = sum(p.price for p in chunk) / len(chunk)
            points.append({
                "index": i // window + 1,
                "label": f"第{i // window + 1}档",
                "avg_price": round(avg, 2),
                "count": len(chunk),
            })
        return points

    # ------------------------------------------------------------------
    # 性价比推荐
    # ------------------------------------------------------------------
    @staticmethod
    def _pick_recommendations(products: List[Product]) -> List[Product]:
        """选取性价比最优商品

        规则：value_score 前 30%，且至少 1 个，最多 5 个。
        在同分情况下优先选择价格更低者。
        """
        ranked = sorted(products, key=lambda p: (-p.value_score, p.price))
        n = max(1, math.ceil(len(ranked) * 0.3))
        picks = ranked[:min(n, 5)]
        for p in picks:
            p.is_recommended = True
        return picks
