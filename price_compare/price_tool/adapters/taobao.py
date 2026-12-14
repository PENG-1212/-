"""淘宝 / 天猫 (Taobao) 采集适配器

淘宝搜索依赖登录态与动态接口（mtop），反爬极强。
真实模式尝试通过移动端 H5 接口获取；失败则降级 Mock。
"""
from __future__ import annotations

import json
import logging
import re
from typing import List

import requests

from ..models import Product
from .base import BaseAdapter

logger = logging.getLogger(__name__)

TB_SEARCH_URL = "https://s.taobao.com/search"


class TaobaoAdapter(BaseAdapter):
    platform = "taobao"
    display_name = "淘宝"

    DEFAULT_HEADERS = {
        "User-Agent": (
            "Mozilla/5.0 (iPhone; CPU iPhone OS 17_0 like Mac OS X) "
            "AppleWebKit/605.1.15 (KHTML, like Gecko) "
            "Version/17.0 Mobile/15E148 Safari/604.1"
        ),
    }

    def _fetch_real(self, keyword: str, limit: int) -> List[Product]:
        """从淘宝搜索页采集

        淘宝搜索结果通过 JS 动态加载，HTML 内嵌 ``g_page_config`` JSON。
        需有效 Cookie（含 _m_h5_tk）；无 Cookie 时返回空触发降级。
        """
        products: List[Product] = []
        try:
            resp = requests.get(
                TB_SEARCH_URL,
                params={"q": keyword, "s": "0", "sort": "price-asc"},
                headers=self.DEFAULT_HEADERS,
                timeout=self.timeout,
            )
            resp.encoding = "utf-8"
            html = resp.text
        except Exception as exc:  # noqa: BLE001
            logger.debug("Taobao 请求失败: %s", exc)
            return products

        # 尝试提取内嵌 JSON
        json_match = re.search(r'g_page_config\s*=\s*({.*?});', html, re.S)
        if not json_match:
            logger.debug("Taobao 未找到 g_page_config，可能需要登录")
            return products

        try:
            data = json.loads(json_match.group(1))
            items = (
                data.get("mods", {})
                .get("itemlist", {})
                .get("data", {})
                .get("auctions", [])
            )
        except (json.JSONDecodeError, KeyError):
            return products

        for item in items[:limit]:
            try:
                product = self._parse_item(item, keyword)
                if product:
                    products.append(product)
            except Exception:  # noqa: BLE001
                continue
        logger.info("Taobao 真实采集到 %d 条", len(products))
        return products

    @staticmethod
    def _parse_item(item: dict, keyword: str):
        title = re.sub(r"<[^>]+>", "", item.get("title", "")).strip()
        if not title:
            return None
        price = float(item.get("view_price", 0))
        sales_str = item.get("view_sales", "0人付款")
        sales = int(re.sub(r"\D", "", sales_str) or 0)
        nid = item.get("nid", "")
        shop = item.get("nick", "淘宝店铺")

        return Product(
            platform="taobao",
            keyword=keyword,
            title=title,
            price=price,
            sales=sales,
            shop_name=shop,
            shop_rating=float(item.get("shopcard", {}).get("shopScore", 4.7)),
            url=f"https://item.taobao.com/item.htm?id={nid}",
        )
