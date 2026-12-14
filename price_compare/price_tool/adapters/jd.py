"""京东 (JD) 采集适配器

真实模式通过京东搜索接口抓取；因京东反爬严格（需 Cookie / 风控），
实际运行时大概率降级到 Mock 数据。真实逻辑保留作为架构示例。
"""
from __future__ import annotations

import logging
import re
from typing import List

import requests

from ..models import Product
from .base import BaseAdapter

logger = logging.getLogger(__name__)

JD_SEARCH_URL = "https://search.jd.com/Search"


class JDAdapter(BaseAdapter):
    platform = "jd"
    display_name = "京东"

    DEFAULT_HEADERS = {
        "User-Agent": (
            "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
            "AppleWebKit/537.36 (KHTML, like Gecko) "
            "Chrome/124.0.0.0 Safari/537.36"
        ),
        "Referer": "https://www.jd.com/",
    }

    def _fetch_real(self, keyword: str, limit: int) -> List[Product]:
        """从京东搜索页采集商品列表

        京东搜索结果为服务端渲染 HTML，可解析 ``gl-item`` 节点。
        实际环境中需携带有效 Cookie，否则会被重定向到验证页。
        """
        products: List[Product] = []
        try:
            resp = requests.get(
                JD_SEARCH_URL,
                params={"keyword": keyword, "enc": "utf-8", "psort": "3"},
                headers=self.DEFAULT_HEADERS,
                timeout=self.timeout,
            )
            resp.encoding = "utf-8"
            html = resp.text
        except Exception as exc:  # noqa: BLE001
            logger.debug("JD 请求失败: %s", exc)
            return products

        # 解析 SKU 块
        blocks = re.findall(r'<li class="gl-item".*?</li>', html, re.S)
        for block in blocks[:limit]:
            try:
                product = self._parse_block(block, keyword)
                if product:
                    products.append(product)
            except Exception:  # noqa: BLE001
                continue
        logger.info("JD 真实采集到 %d 条", len(products))
        return products

    @staticmethod
    def _parse_block(block: str, keyword: str):
        # SKU 链接
        url_match = re.search(r'href="//item.jd.com/(\d+)\.html"', block)
        if not url_match:
            return None
        sku_id = url_match.group(1)

        # 标题（去除标签）
        title_match = re.search(r'<div class="p-name.*?">(.*?)</div>', block, re.S)
        title = re.sub(r"<[^>]+>", "", title_match.group(1)).strip() if title_match else ""
        if not title:
            return None

        # 价格
        price_match = re.search(r'&yen;([\d.]+)', block)
        price = float(price_match.group(1)) if price_match else 0.0

        # 店铺
        shop_match = re.search(r'<a[^>]*class="curr-shop[^"]*"[^>]*>(.*?)</a>', block, re.S)
        shop = re.sub(r"<[^>]+>", "", shop_match.group(1)).strip() if shop_match else "京东自营"

        return Product(
            platform="jd",
            keyword=keyword,
            title=title,
            price=price,
            sales=0,
            shop_name=shop,
            shop_rating=4.8,
            url=f"https://item.jd.com/{sku_id}.html",
        )
