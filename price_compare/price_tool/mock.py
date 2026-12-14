"""Mock 数据生成器

根据关键词生成逼真的商品示例数据，用于演示与降级场景。
价格区间会根据关键词推断的商品品类自动调整。
"""
from __future__ import annotations

import hashlib
import random
from typing import List

from .models import Product


# —— 品类价格区间推断表 ——
# 根据关键词中的品类词推断合理价格区间 (min, max) 元
CATEGORY_PRICE_RULES: list[tuple[list[str], tuple[float, float]]] = [
    (["手机", "phone", "iphone"], (1500, 9999)),
    (["耳机", "earphone", "headphone", "蓝牙"], (49, 2999)),
    (["电脑", "笔记本", "laptop", "notebook"], (2500, 15999)),
    (["电视", "tv", "显示器", "monitor"], (800, 12999)),
    (["键盘", "鼠标", "keyboard", "mouse"], (29, 899)),
    (["充电宝", "充电器", "数据线", "cable", "charger"], (15, 299)),
    (["衣服", "t恤", "外套", "衬衫", "shirt", "服装"], (39, 699)),
    (["鞋", "运动鞋", "sneaker", "shoe"], (89, 1599)),
    (["零食", "食品", "饮料", "food"], (9, 199)),
    (["书", "book", "图书"], (15, 129)),
    (["水杯", "杯子", "保温杯", "cup"], (19, 399)),
    (["手表", "watch", "手环"], (79, 2999)),
    (["空调", "冰箱", "洗衣机", "家电"], (999, 9999)),
    (["玩具", "积木", "toy"], (29, 599)),
]


def _infer_price_range(keyword: str) -> tuple[float, float]:
    kw = keyword.lower()
    for tags, rng in CATEGORY_PRICE_RULES:
        if any(t in kw for t in tags):
            return rng
    return (29, 999)  # 默认区间


# —— 标题词库 ——
BRAND_PREFIX = {
    "jd": ["京东自营", "京东超市"],
    "taobao": ["天猫旗舰", "淘宝热销"],
    "pdd": ["百亿补贴", "拼多多精选"],
}
QUALIFIERS = [
    "新款", "2024升级版", "官方正品", "全国联保", "限时特价",
    "套装版", "大容量", "高配版", "学生款", "商务版", "顶配",
]
SPECS = [
    "16G+512G", "8G+256G", "12G+256G", "32G+1T", "标准版",
    "Pro Max", "青春版", "旗舰版", "Ultra", "SE",
]


class MockGenerator:
    """生成与关键词相关的逼真商品数据"""

    def generate(self, platform: str, keyword: str, limit: int) -> List[Product]:
        rng = random.Random(hashlib.md5(f"{platform}{keyword}".encode()).hexdigest())
        price_min, price_max = _infer_price_range(keyword)
        products: List[Product] = []

        shop_pool = self._shop_pool(platform, rng)
        n = max(limit, 5) if limit < 5 else limit

        for i in range(n):
            # 价格服从类正态分布，集中在中低区间
            base = rng.gauss(
                (price_min + price_max) / 2.5,
                (price_max - price_min) / 4,
            )
            price = round(max(price_min, min(price_max, base)), 1)

            # 原价通常更高
            original = round(price * rng.uniform(1.1, 1.8), 1) if rng.random() > 0.3 else None

            # 销量：拼多多普遍偏高，京东中等，淘宝波动大
            sales = self._gen_sales(platform, rng)

            title = self._gen_title(platform, keyword, rng, i)

            shop = rng.choice(shop_pool)
            shop_rating = round(rng.uniform(4.3, 4.98), 2)

            sku_id = rng.randint(10000000, 99999999)
            url = self._gen_url(platform, sku_id)

            products.append(Product(
                platform=platform,
                keyword=keyword,
                title=title,
                price=price,
                original_price=original,
                sales=sales,
                shop_name=shop,
                shop_rating=shop_rating,
                url=url,
                image_url="",
            ))
        return products

    @staticmethod
    def _gen_title(platform: str, keyword: str, rng: random.Random, idx: int) -> str:
        parts = [rng.choice(BRAND_PREFIX.get(platform, ["官方"])) + " "]
        parts.append(keyword)
        if rng.random() > 0.4:
            parts.append(" " + rng.choice(SPECS))
        parts.append(" " + rng.choice(QUALIFIERS))
        return "".join(parts)

    @staticmethod
    def _gen_sales(platform: str, rng: random.Random) -> int:
        if platform == "pdd":
            return rng.randint(5000, 200000)
        if platform == "jd":
            return rng.randint(500, 50000)
        return rng.randint(100, 80000)

    @staticmethod
    def _shop_pool(platform: str, rng: random.Random) -> list[str]:
        pools = {
            "jd": ["京东自营旗舰店", "官方旗舰店", "京东超市", "品牌授权店", "数码专营店"],
            "taobao": ["天猫旗舰店", "淘宝精选店", "品牌专卖", "潮品数码", "优品生活馆", "官方直营店"],
            "pdd": ["百亿补贴官方", "品牌特卖店", "工厂直供", "拼购旗舰店", "优选好货店"],
        }
        return pools.get(platform, ["官方店铺"])

    @staticmethod
    def _gen_url(platform: str, sku_id: int) -> str:
        if platform == "jd":
            return f"https://item.jd.com/{sku_id}.html"
        if platform == "taobao":
            return f"https://item.taobao.com/item.htm?id={sku_id}"
        if platform == "pdd":
            return f"https://mobile.yangkeduo.com/goods.html?goods_id={sku_id}"
        return f"https://example.com/item/{sku_id}"
