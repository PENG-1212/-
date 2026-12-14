"""数据模型定义"""
from __future__ import annotations

import hashlib
import time
from dataclasses import dataclass, field, asdict
from typing import Optional


@dataclass
class Product:
    """统一的商品数据结构，适配所有平台采集结果"""

    platform: str               # jd / taobao / pdd
    keyword: str                # 搜索关键词
    title: str                  # 商品标题
    price: float                # 当前价格（元）
    original_price: Optional[float] = None   # 原价/划线价
    sales: int = 0              # 销量（件/月销）
    shop_name: str = ""         # 店铺名称
    shop_rating: float = 0.0    # 店铺评分 0-5
    url: str = ""               # 商品链接
    image_url: str = ""         # 主图链接
    timestamp: float = field(default_factory=time.time)

    # —— 分析阶段填充 ——
    value_score: float = 0.0    # 性价比得分 0-100
    is_recommended: bool = False
    price_rank: int = 0         # 价格排名（升序）

    @property
    def product_id(self) -> str:
        """根据平台+标题+价格生成稳定指纹，用于去重"""
        raw = f"{self.platform}|{self._normalize_title()}|{self.price:.2f}"
        return hashlib.md5(raw.encode()).hexdigest()[:12]

    def _normalize_title(self) -> str:
        return "".join(self.title.lower().split())

    def to_dict(self) -> dict:
        return asdict(self)


@dataclass
class AnalysisReport:
    """一次采集+分析的结果汇总"""

    keyword: str
    total_count: int
    products: list[Product]
    platform_stats: list[dict]          # 各平台统计
    price_distribution: list[dict]      # 价格区间分布
    trend_points: list[dict]            # 价格趋势模拟点
    recommendations: list[Product]      # 性价比推荐
    collected_at: float = field(default_factory=time.time)

    def to_dict(self) -> dict:
        return {
            "keyword": self.keyword,
            "total_count": self.total_count,
            "products": [p.to_dict() for p in self.products],
            "platform_stats": self.platform_stats,
            "price_distribution": self.price_distribution,
            "trend_points": self.trend_points,
            "recommendations": [p.to_dict() for p in self.recommendations],
            "collected_at": self.collected_at,
        }
