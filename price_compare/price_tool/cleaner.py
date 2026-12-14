"""数据清洗模块

负责：去重、价格规范化、缺失值填充、异常值过滤。
"""
from __future__ import annotations

import logging
import re
from difflib import SequenceMatcher
from typing import List

from .models import Product

logger = logging.getLogger(__name__)


class DataCleaner:
    # 标题相似度阈值，高于此值视为重复
    TITLE_SIMILARITY_THRESHOLD = 0.85

    def clean(self, products: List[Product]) -> List[Product]:
        if not products:
            return []

        # 1. 规范化
        for p in products:
            self._normalize(p)

        # 2. 过滤无效
        products = [p for p in products if self._is_valid(p)]
        logger.info("清洗：过滤无效数据后剩 %d 条", len(products))

        # 3. 去重
        products = self._deduplicate(products)
        logger.info("清洗：去重后剩 %d 条", len(products))

        return products

    @staticmethod
    def _normalize(p: Product) -> None:
        """规范化字段"""
        p.title = re.sub(r"\s+", " ", p.title).strip()
        p.shop_name = p.shop_name.strip() or "未知店铺"
        if p.price < 0:
            p.price = 0.0
        if p.original_price and p.original_price <= p.price:
            p.original_price = None
        if p.sales < 0:
            p.sales = 0
        # 店铺评分缺失填充
        if not p.shop_rating or p.shop_rating <= 0:
            p.shop_rating = 4.5

    @staticmethod
    def _is_valid(p: Product) -> bool:
        """有效性校验"""
        if not p.title or len(p.title) < 2:
            return False
        if p.price <= 0:
            return False
        if p.price > 999999:
            return False
        return True

    def _deduplicate(self, products: List[Product]) -> List[Product]:
        """去重：先按 product_id 精确去重，再按标题相似度模糊去重"""
        # 精确去重
        seen_ids: set[str] = set()
        unique: List[Product] = []
        for p in products:
            if p.product_id in seen_ids:
                continue
            seen_ids.add(p.product_id)
            unique.append(p)

        # 模糊去重（同平台内标题高度相似视为重复，保留价格更低者）
        result: List[Product] = []
        for p in unique:
            dup_idx = self._find_similar(p, result)
            if dup_idx is not None:
                existing = result[dup_idx]
                if p.price < existing.price:
                    result[dup_idx] = p
            else:
                result.append(p)
        return result

    def _find_similar(self, target: Product, pool: List[Product]) -> int | None:
        for i, p in enumerate(pool):
            if p.platform != target.platform:
                continue
            ratio = SequenceMatcher(None, target._normalize_title(), p._normalize_title()).ratio()
            if ratio >= self.TITLE_SIMILARITY_THRESHOLD:
                return i
        return None
