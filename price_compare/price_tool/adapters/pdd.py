"""拼多多 (Pinduoduo) 采集适配器

拼多多无公开 Web 搜索入口，主要通过 App / 小程序 API。
真实模式尝试移动端接口；无有效 token 时降级 Mock。
"""
from __future__ import annotations

import logging
import re
from typing import List

import requests

from ..models import Product
from .base import BaseAdapter

logger = logging.getLogger(__name__)


class PDDAdapter(BaseAdapter):
    platform = "pdd"
    display_name = "拼多多"

    DEFAULT_HEADERS = {
        "User-Agent": (
            "Mozilla/5.0 (iPhone; CPU iPhone OS 17_0 like Mac OS X) "
            "AppleWebKit/605.1.15 (KHTML, like Gecko) "
            "Version/17.0 Mobile/15E148 Safari/604.1"
        ),
        "Referer": "https://mobile.yangkeduo.com/",
    }

    def _fetch_real(self, keyword: str, limit: int) -> List[Product]:
        """从拼多多移动端采集

        拼多多搜索需 ``anti_content`` 风控参数与 accessToken，
        无有效凭证时接口返回空或错误，自动降级 Mock。
        """
        products: List[Product] = []
        api_url = "https://mobile.yangkeduo.com/proxy/api/search/goods"
        try:
            resp = requests.get(
                api_url,
                params={"keyword": keyword, "page": 1, "size": limit, "sort": "price_asc"},
                headers=self.DEFAULT_HEADERS,
                timeout=self.timeout,
            )
            data = resp.json()
        except Exception as exc:  # noqa: BLE001
            logger.debug("PDD 请求失败: %s", exc)
            return products

        items = data.get("goods_list") or data.get("data", {}).get("list", [])
        for item in items[:limit]:
            try:
                product = self._parse_item(item, keyword)
                if product:
                    products.append(product)
            except Exception:  # noqa: BLE001
                continue
        logger.info("PDD 真实采集到 %d 条", len(products))
        return products

    @staticmethod
    def _parse_item(item: dict, keyword: str):
        title = re.sub(r"<[^>]+>", "", item.get("goods_name", "")).strip()
        if not title:
            return None
        price = float(item.get("min_normal_price", 0)) / 100  # 接口返回分
        sales = int(item.get("cnt", 0))
        goods_id = item.get("goods_id", "")
        mall = item.get("mall_name", "拼多多店铺")

        return Product(
            platform="pdd",
            keyword=keyword,
            title=title,
            price=price,
            sales=sales,
            shop_name=mall,
            shop_rating=float(item.get("mall_score", 4.6)),
            url=f"https://mobile.yangkeduo.com/goods.html?goods_id={goods_id}",
        )
