"""采集适配器基类

每个平台的采集器继承此类，实现 ``_fetch_real`` 进行真实抓取。
当真实抓取不可用（反爬 / 需登录 / 无网络）时自动回退到 ``MockGenerator``
生成与关键词相关的逼真示例数据，保证工具始终可运行。
"""
from __future__ import annotations

import logging
from abc import ABC, abstractmethod
from typing import List

from ..models import Product
from ..mock import MockGenerator

logger = logging.getLogger(__name__)


class BaseAdapter(ABC):
    platform: str = "base"
    display_name: str = "基础平台"

    def __init__(self, use_mock: bool = True, timeout: int = 10):
        self.use_mock = use_mock
        self.timeout = timeout
        self._mock = MockGenerator()

    def search(self, keyword: str, limit: int = 20) -> List[Product]:
        """搜索入口：真实抓取失败时自动降级到 Mock 数据"""
        if self.use_mock:
            logger.info("[%s] 使用 Mock 模式采集关键词: %s", self.platform, keyword)
            return self._fetch_mock(keyword, limit)

        try:
            results = self._fetch_real(keyword, limit)
            if not results:
                logger.warning("[%s] 真实采集返回空，降级 Mock", self.platform)
                return self._fetch_mock(keyword, limit)
            return results
        except Exception as exc:  # noqa: BLE001
            logger.warning("[%s] 真实采集失败(%s)，降级 Mock", self.platform, exc)
            return self._fetch_mock(keyword, limit)

    @abstractmethod
    def _fetch_real(self, keyword: str, limit: int) -> List[Product]:
        """子类实现真实抓取逻辑"""
        ...

    def _fetch_mock(self, keyword: str, limit: int) -> List[Product]:
        return self._mock.generate(self.platform, keyword, limit)
