from .base import BaseAdapter
from .jd import JDAdapter
from .taobao import TaobaoAdapter
from .pdd import PDDAdapter

ADAPTER_MAP = {
    "jd": JDAdapter,
    "taobao": TaobaoAdapter,
    "pdd": PDDAdapter,
}

__all__ = ["BaseAdapter", "JDAdapter", "TaobaoAdapter", "PDDAdapter", "ADAPTER_MAP"]
