"""核心编排模块

串联：采集 → 清洗 → 分析 → 可视化，提供统一入口。
"""
from __future__ import annotations

import logging
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from typing import List, Optional

from .adapters import ADAPTER_MAP
from .analyzer import Analyzer
from .cleaner import DataCleaner
from .models import Product, AnalysisReport
from .visualizer import Visualizer

logger = logging.getLogger(__name__)


class PriceCompareEngine:
    """价格采集对比引擎"""

    def __init__(self, platforms: Optional[List[str]] = None, use_mock: bool = True):
        self.platforms = platforms or ["jd", "taobao", "pdd"]
        self.use_mock = use_mock
        self.cleaner = DataCleaner()
        self.analyzer = Analyzer()
        self.visualizer = Visualizer()

    def run(
        self,
        keyword: str,
        limit_per_platform: int = 15,
        generate_charts: bool = False,
        chart_dir: str = "charts",
    ) -> AnalysisReport:
        """执行完整采集分析流程"""
        start = time.time()
        logger.info("=== 开始采集关键词「%s」 ===", keyword)

        # 并发采集各平台
        products = self._collect(keyword, limit_per_platform)
        logger.info("采集完成，共 %d 条原始数据 (%.2fs)", len(products), time.time() - start)

        # 清洗
        products = self.cleaner.clean(products)
        logger.info("清洗去重后 %d 条", len(products))

        # 分析
        report = self.analyzer.analyze(products, keyword)

        # 可视化
        if generate_charts and report.products:
            report_dict = report.to_dict()
            chart_paths = self.visualizer.render_all(report, chart_dir)
            report_dict["chart_paths"] = chart_paths
            logger.info("图表: %s", chart_paths)

        logger.info(
            "=== 分析完成: %d 条商品, %d 条推荐 (%.2fs) ===",
            report.total_count, len(report.recommendations), time.time() - start,
        )
        return report

    def _collect(self, keyword: str, limit: int) -> List[Product]:
        """多平台并发采集"""
        products: List[Product] = []
        adapters = []
        for plat in self.platforms:
            cls = ADAPTER_MAP.get(plat)
            if not cls:
                logger.warning("未知平台: %s", plat)
                continue
            adapters.append(cls(use_mock=self.use_mock))

        with ThreadPoolExecutor(max_workers=len(adapters)) as pool:
            futures = {
                pool.submit(adapter.search, keyword, limit): adapter.platform
                for adapter in adapters
            }
            for future in as_completed(futures):
                plat = futures[future]
                try:
                    items = future.result()
                    products.extend(items)
                    logger.info("[%s] 返回 %d 条", plat, len(items))
                except Exception as exc:  # noqa: BLE001
                    logger.error("[%s] 采集异常: %s", plat, exc)
        return products
