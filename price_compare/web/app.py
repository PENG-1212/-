"""Flask Web 后端

提供:
  GET  /            → 演示页面 (含初始化示例数据)
  GET  /api/sample  → 初始化示例数据与结果
  POST /api/search  → 现场运行采集脚本
  GET  /api/health  → 健康检查
"""
from __future__ import annotations

import logging
import os
import sys

from flask import Flask, jsonify, request, send_from_directory

# 确保能导入 price_tool 包
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from price_tool.core import PriceCompareEngine

logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(message)s")
logger = logging.getLogger(__name__)

app = Flask(__name__, static_folder=None, template_folder=None)

WEB_DIR = os.path.dirname(os.path.abspath(__file__))
TEMPLATE_DIR = os.path.join(WEB_DIR, "templates")

# 全局引擎实例 (Mock 模式，开箱即用)
engine = PriceCompareEngine(platforms=["jd", "taobao", "pdd"], use_mock=True)


# ─────────────────────────── 页面路由 ───────────────────────────

@app.route("/")
def index():
    return send_from_directory(TEMPLATE_DIR, "index.html")


# ─────────────────────────── API 路由 ───────────────────────────

@app.route("/api/health")
def health():
    return jsonify({"status": "ok", "version": "1.0.0"})


@app.route("/api/sample")
def sample():
    """返回初始化示例数据 + 对应分析结果

    页面首次加载时调用，展示数据示例与结果示例。
    """
    keyword = "蓝牙耳机"
    report = engine.run(keyword=keyword, limit_per_platform=8)
    return jsonify({
        "ok": True,
        "keyword": keyword,
        "report": report.to_dict(),
        "note": "这是初始化示例数据（Mock 生成），用于展示数据格式与分析结果。输入关键词后可现场运行采集。",
    })


@app.route("/api/search", methods=["POST"])
def search():
    """现场运行采集脚本

    请求体: {"keyword": "...", "platforms": ["jd","taobao","pdd"], "limit": 15}
    """
    data = request.get_json(silent=True) or {}
    keyword = (data.get("keyword") or "").strip()
    if not keyword:
        return jsonify({"ok": False, "error": "关键词不能为空"}), 400

    platforms = data.get("platforms") or ["jd", "taobao", "pdd"]
    limit = int(data.get("limit", 15))
    limit = max(1, min(limit, 50))

    eng = PriceCompareEngine(platforms=platforms, use_mock=True)
    report = eng.run(keyword=keyword, limit_per_platform=limit)
    return jsonify({
        "ok": True,
        "keyword": keyword,
        "report": report.to_dict(),
    })


@app.errorhandler(404)
def not_found(_):
    return jsonify({"ok": False, "error": "Not Found"}), 404


@app.errorhandler(500)
def server_error(e):
    logger.exception("服务器错误: %s", e)
    return jsonify({"ok": False, "error": "服务器内部错误"}), 500


def main():
    port = int(os.environ.get("PORT", 5000))
    host = os.environ.get("HOST", "0.0.0.0")
    logger.info("启动 Web 服务: http://%s:%d", host, port)
    app.run(host=host, port=port, debug=os.environ.get("DEBUG", "").lower() in ("1", "true"))


if __name__ == "__main__":
    main()
