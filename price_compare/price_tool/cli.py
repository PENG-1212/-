"""命令行工具入口

用法示例:
    python -m price_tool.cli search "蓝牙耳机"
    python -m price_tool.cli search "蓝牙耳机" --platforms jd pdd --limit 10 --json --chart
    python -m price_tool.cli search "蓝牙耳机" --csv out.csv
"""
from __future__ import annotations

import argparse
import json
import logging
import sys
from pathlib import Path

from .core import PriceCompareEngine

# 平台 -> 中文名
PLATFORM_NAMES = {"jd": "京东", "taobao": "淘宝", "pdd": "拼多多"}


def setup_logging(verbose: bool):
    level = logging.DEBUG if verbose else logging.INFO
    logging.basicConfig(
        level=level,
        format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
        datefmt="%H:%M:%S",
    )


def cmd_search(args: argparse.Namespace):
    engine = PriceCompareEngine(
        platforms=args.platforms,
        use_mock=args.mock,
    )
    report = engine.run(
        keyword=args.keyword,
        limit_per_platform=args.limit,
        generate_charts=args.chart,
        chart_dir=args.chart_dir,
    )

    data = report.to_dict()

    # JSON 输出
    if args.json:
        print(json.dumps(data, ensure_ascii=False, indent=2))
        return

    # CSV 输出
    if args.csv:
        _write_csv(report, args.csv)
        print(f"CSV 已保存到 {args.csv}")
        return

    # 默认终端表格输出
    _print_report(report, args)


def _print_report(report, args):
    print()
    print(f"  ╔══════════════════════════════════════════════════════════╗")
    print(f"  ║  电商价格对比报告  关键词:「{report.keyword}」" + " " * max(0, 24 - len(report.keyword) * 2) + "║")
    print(f"  ╚══════════════════════════════════════════════════════════╝")
    print(f"  共采集 {report.total_count} 件商品\n")

    # 平台统计
    if report.platform_stats:
        print("  ── 各平台对比 ──────────────────────────────────────────")
        print(f"  {'平台':<8} {'数量':>4} {'最低价':>8} {'均价':>8} {'最高价':>8} {'均评分':>6} {'总销量':>10}")
        for s in report.platform_stats:
            print(f"  {s['display_name']:<6} {s['count']:>4} ¥{s['min_price']:>7.2f} ¥{s['avg_price']:>7.2f} ¥{s['max_price']:>7.2f} {s['avg_rating']:>6.2f} {s['total_sales']:>10,}")
        print()

    # 性价比推荐
    if report.recommendations:
        print("  ── 性价比推荐 TOP ────────────────────────────────────────")
        for i, p in enumerate(report.recommendations, 1):
            star = "★"
            print(f"  {star} [{i}] {p.title[:40]}")
            print(f"       {PLATFORM_NAMES.get(p.platform, p.platform):>4} | ¥{p.price:<8.2f} | 销量{p.sales:,} | 评分{p.shop_rating} | 性价比{p.value_score}")
            print(f"       {p.url}")
        print()

    # 商品明细（按价格升序）
    print("  ── 全部商品 (按价格升序) ────────────────────────────────")
    print(f"  {'#':>3} {'平台':<4} {'价格':>9} {'销量':>8} {'评分':>5} {'得分':>5}  标题")
    print(f"  {'─'*80}")
    for p in report.products:
        rec = " ★" if p.is_recommended else "  "
        print(f"  {p.price_rank:>3}{rec}{PLATFORM_NAMES.get(p.platform, p.platform):<4} ¥{p.price:<8.2f} {p.sales:>7,} {p.shop_rating:>5.2f} {p.value_score:>5.1f}  {p.title[:38]}")
    print()

    if args.chart:
        print(f"  图表已保存至目录: {args.chart_dir}/")


def _write_csv(report, path: str):
    import csv
    with open(path, "w", newline="", encoding="utf-8-sig") as f:
        w = csv.writer(f)
        w.writerow(["排名", "平台", "标题", "价格", "原价", "销量", "店铺", "店铺评分", "性价比得分", "推荐", "链接"])
        for p in report.products:
            w.writerow([
                p.price_rank,
                PLATFORM_NAMES.get(p.platform, p.platform),
                p.title,
                p.price,
                p.original_price or "",
                p.sales,
                p.shop_name,
                p.shop_rating,
                p.value_score,
                "是" if p.is_recommended else "",
                p.url,
            ])


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="price_tool",
        description="电商商品价格自动化采集与对比工具",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
示例:
  python -m price_tool.cli search "蓝牙耳机"
  python -m price_tool.cli search "手机" --platforms jd pdd --limit 10 --json
  python -m price_tool.cli search "键盘" --csv result.csv --chart
        """,
    )
    sub = parser.add_subparsers(dest="command", required=True)

    sp = sub.add_parser("search", help="按关键词搜索采集")
    sp.add_argument("keyword", help="搜索关键词")
    sp.add_argument("--platforms", nargs="+", default=["jd", "taobao", "pdd"],
                    choices=["jd", "taobao", "pdd"], help="选择平台 (默认全部)")
    sp.add_argument("--limit", type=int, default=15, help="每个平台采集数量 (默认15)")
    sp.add_argument("--mock", action="store_true", default=True,
                    help="使用 Mock 数据模式 (默认开启，真实抓取需 --no-mock)")
    sp.add_argument("--no-mock", dest="mock", action="store_false",
                    help="尝试真实抓取 (失败自动降级 Mock)")
    sp.add_argument("--json", action="store_true", help="输出 JSON")
    sp.add_argument("--csv", metavar="FILE", help="输出 CSV 到文件")
    sp.add_argument("--chart", action="store_true", help="生成 matplotlib 图表")
    sp.add_argument("--chart-dir", default="charts", help="图表输出目录")
    sp.add_argument("-v", "--verbose", action="store_true", help="详细日志")
    sp.set_defaults(func=cmd_search)

    return parser


def main(argv=None):
    parser = build_parser()
    args = parser.parse_args(argv)
    setup_logging(getattr(args, "verbose", False))
    args.func(args)


if __name__ == "__main__":
    main()
