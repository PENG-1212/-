#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
免费节点聚合工具 (Free Node Aggregator)
=====================================
从多个公开来源抓取免费节点 (vmess / vless / ss / trojan / ssr),
解析去重后输出三种订阅格式:
  - Clash / Mihomo  YAML        -> output/clash.yaml
  - V2Ray base64 订阅            -> output/v2ray.txt
  - sing-box JSON                -> output/singbox.json

用法:
    python3 freenode.py                 # 抓取并生成全部格式
    python3 freenode.py --test          # 额外做 TCP 连通性测试, 过滤不可用节点
    python3 freenode.py --no-fetch      # 只用 output/nodes.txt 重新生成订阅(不联网)
    python3 freenode.py --limit 80      # 最多保留 80 个节点
    python3 freenode.py --serve         # 启动 HTTP 订阅服务, 手机同局域网扫码直连
    python3 freenode.py --serve --port 8888
"""

import argparse
import base64
import json
import re
import socket
import sys
import time
from urllib.parse import urlparse, parse_qs, unquote, quote

try:
    import requests
except ImportError:
    sys.exit("缺少 requests 库, 请先执行: pip install requests pyyaml")

import yaml

# ---------------------------------------------------------------------------
# 配置: 公开免费节点来源 (订阅链接 / base64 订阅 / 节点明文列表均可)
# 这些是社区公开的聚合仓库, 会随时间变化, 失效可直接删除或替换。
# ---------------------------------------------------------------------------
SOURCES = [
    # 已验证可用 (2026-12); 这些社区仓库会不定期变动, 失效直接删除/替换即可
    "https://raw.githubusercontent.com/freefq/free/master/v2",
    "https://raw.githubusercontent.com/ermaozi/get_subscribe/main/subscribe/v2ray.txt",
    "https://raw.githubusercontent.com/ermaozi/get_subscribe/main/subscribe/clash.yml",
    "https://raw.githubusercontent.com/anaer/Sub/main/clash.yaml",
    "https://raw.githubusercontent.com/Jsnzkpg/Jsnzkpg/Jsnzkpg/Jsnzkpg",
]

HEADERS = {
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
                  "AppleWebKit/537.36 (KHTML, like Gecko) "
                  "Chrome/120.0 Safari/537.36",
    "Accept": "*/*",
}

TIMEOUT = 12
SCHEMES = ("vmess://", "vless://", "ss://", "ssr://", "trojan://", "hysteria2://", "hy2://")


# ---------------------------------------------------------------------------
# 工具函数
# ---------------------------------------------------------------------------
def b64decode_safe(text: str) -> str:
    """容错的 base64 解码, 自动补 padding, 失败返回原文本。"""
    text = text.strip().replace("\n", "").replace("\r", "")
    # 统一为标准 base64 (处理 -_ 与 +/)
    try:
        padding = "=" * (-len(text) % 4)
        return base64.urlsafe_b64decode(text + padding).decode("utf-8", errors="ignore")
    except Exception:
        try:
            padding = "=" * (-len(text) % 4)
            return base64.b64decode(text + padding).decode("utf-8", errors="ignore")
        except Exception:
            return ""


def safe_int(v, default=0):
    try:
        return int(v)
    except (TypeError, ValueError):
        return default


def unique_name(base: str, used: set) -> str:
    """生成不冲突的节点名。"""
    if not base:
        base = "node"
    name = base
    i = 2
    while name in used:
        name = f"{base}-{i}"
        i += 1
    used.add(name)
    return name


# ---------------------------------------------------------------------------
# 抓取
# ---------------------------------------------------------------------------
def fetch_source(url: str):
    """返回单个来源解析出的节点链接列表。"""
    try:
        r = requests.get(url, headers=HEADERS, timeout=TIMEOUT)
        if r.status_code != 200:
            print(f"  [skip] {url} -> HTTP {r.status_code}")
            return []
        text = r.text.strip()
    except Exception as e:
        print(f"  [err ] {url} -> {e}")
        return []

    lines = []
    # 先尝试整体 base64 解码 (很多订阅是整段 base64)
    if not text.startswith(("#",) + SCHEMES) and not text.lstrip().startswith(("{", "-")):
        decoded = b64decode_safe(text)
        if decoded and any(decoded.startswith(s) or ("\n" + s) in decoded for s in SCHEMES):
            text = decoded

    for raw in text.splitlines():
        line = raw.strip()
        if line.startswith(SCHEMES):
            lines.append(line)
        elif line.startswith("- ") and "://" in line:
            # clash yaml 里的节点行 - name: xxx; 但这里我们只取链接
            pass

    # 没拿到明文链接则尝试按 clash yaml 解析重建 (配置文件常以 allow-lan: 等开头)
    if not lines:
        lines = extract_links_from_clash_yaml(text)

    return lines


def extract_links_from_clash_yaml(text: str):
    """从 clash yaml 中尽可能还原节点链接 (vmess/vless/ss/trojan)。"""
    out = []
    try:
        data = yaml.safe_load(text)
    except Exception:
        return out
    proxies = data.get("proxies") if isinstance(data, dict) else None
    if not proxies:
        return out
    for p in proxies:
        try:
            t = p.get("type")
            server = p.get("server")
            port = p.get("port")
            name = p.get("name", "")
            if t == "vmess":
                obj = {
                    "v": "2", "ps": name, "add": server, "port": str(port),
                    "id": p.get("uuid", ""), "aid": str(p.get("alterId", 0)),
                    "net": p.get("network", "tcp"), "type": "none",
                    "host": (p.get("ws-opts", {}).get("headers", {}) or {}).get("Host", ""),
                    "path": (p.get("ws-opts", {}) or {}).get("path", "/"),
                    "tls": "tls" if p.get("tls") else "", "sni": p.get("servername", ""),
                    "scy": p.get("cipher", "auto"),
                }
                out.append("vmess://" + base64.b64encode(
                    json.dumps(obj, separators=(",", ":")).encode()).decode())
            elif t == "ss":
                method = p.get("cipher", "aes-256-gcm")
                pwd = p.get("password", "")
                userinfo = base64.urlsafe_b64encode(
                    f"{method}:{pwd}".encode()).decode().rstrip("=")
                out.append(f"ss://{userinfo}@{server}:{port}#{quote(name)}")
            elif t == "trojan":
                pwd = p.get("password", "")
                params = []
                if p.get("sni"):
                    params.append(f"sni={p['sni']}")
                if p.get("network") == "ws":
                    params.append("type=ws")
                    wo = p.get("ws-opts", {}) or {}
                    if wo.get("path"):
                        params.append(f"path={quote(wo['path'], safe='')}")
                qs = ("?" + "&".join(params)) if params else ""
                out.append(f"trojan://{pwd}@{server}:{port}{qs}#{quote(name)}")
        except Exception:
            continue
    return out


def fetch_all():
    print(f"开始抓取 {len(SOURCES)} 个来源 ...")
    all_links = []
    for url in SOURCES:
        print(f"  > {url}")
        links = fetch_source(url)
        print(f"      获得 {len(links)} 条")
        all_links.extend(links)
    return all_links


# ---------------------------------------------------------------------------
# 解析: 每种协议 -> 统一的 node dict
#   {type, name, server, port, ...}
# ---------------------------------------------------------------------------
def parse_node(link: str):
    try:
        if link.startswith("vmess://"):
            return parse_vmess(link)
        if link.startswith("vless://"):
            return parse_vless(link)
        if link.startswith("ss://"):
            return parse_ss(link)
        if link.startswith("trojan://"):
            return parse_trojan(link)
        if link.startswith("ssr://"):
            return parse_ssr(link)
    except Exception as e:
        return None
    return None


def parse_vmess(link: str):
    body = link[len("vmess://"):]
    data = json.loads(b64decode_safe(body))
    return {
        "type": "vmess",
        "name": data.get("ps", "") or "vmess",
        "server": data.get("add", ""),
        "port": safe_int(data.get("port")),
        "uuid": data.get("id", ""),
        "alterId": safe_int(data.get("aid", 0)),
        "cipher": data.get("scy", "auto") or "auto",
        "network": data.get("net", "tcp") or "tcp",
        "tls": (data.get("tls", "") or "") in ("tls", "true", "1"),
        "sni": data.get("sni", "") or data.get("host", "") or "",
        "host": data.get("host", "") or "",
        "path": data.get("path", "/") or "/",
        "flow": "",
        "raw": link,
    }


def _query_get(qs, key, default=""):
    v = qs.get(key, [default])
    return v[0] if v else default


def parse_vless(link: str):
    u = urlparse(link)
    qs = parse_qs(u.query)
    network = _query_get(qs, "type", "tcp")
    return {
        "type": "vless",
        "name": unquote(u.fragment) or "vless",
        "server": u.hostname or "",
        "port": safe_int(u.port),
        "uuid": u.username or "",
        "alterId": 0,
        "cipher": "none",
        "network": network,
        "tls": _query_get(qs, "security") in ("tls", "reality") or "tls" in qs,
        "sni": _query_get(qs, "sni", "") or _query_get(qs, "peer", ""),
        "host": _query_get(qs, "host", "") or _query_get(qs, "sni", ""),
        "path": unquote(_query_get(qs, "path", "/")) or "/",
        "flow": _query_get(qs, "flow", ""),
        "raw": link,
    }


def parse_ss(link: str):
    body = link[len("ss://"):]
    name = ""
    if "#" in body:
        body, name = body.split("#", 1)
        name = unquote(name)
    # SIP002: ss://base64(method:password)@host:port
    if "@" in body:
        userinfo, hostport = body.rsplit("@", 1)
        decoded = b64decode_safe(userinfo)
        if not decoded or ":" not in decoded:
            decoded = userinfo  # 可能没编码
        method, _, password = decoded.partition(":")
        host, _, port = hostport.partition(":")
    else:
        # legacy: ss://base64(method:password@host:port)
        decoded = b64decode_safe(body)
        if "@" not in decoded:
            return None
        userinfo, hostport = decoded.rsplit("@", 1)
        method, _, password = userinfo.partition(":")
        host, _, port = hostport.partition(":")
    return {
        "type": "ss",
        "name": name or "ss",
        "server": host,
        "port": safe_int(port),
        "method": method,
        "password": password,
        "raw": link,
    }


def parse_trojan(link: str):
    u = urlparse(link)
    qs = parse_qs(u.query)
    network = _query_get(qs, "type", "tcp")
    return {
        "type": "trojan",
        "name": unquote(u.fragment) or "trojan",
        "server": u.hostname or "",
        "port": safe_int(u.port),
        "password": unquote(u.username or ""),
        "network": network,
        "tls": True,
        "sni": _query_get(qs, "sni", "") or u.hostname or "",
        "host": _query_get(qs, "host", "") or _query_get(qs, "sni", ""),
        "path": unquote(_query_get(qs, "path", "/")) or "/",
        "raw": link,
    }


def parse_ssr(link: str):
    body = b64decode_safe(link[len("ssr://"):])
    if not body or ":" not in body:
        return None
    # host:port:protocol:method:obfs:base64pass/?params
    main, _, params = body.partition("/?")
    parts = main.split(":")
    if len(parts) < 6:
        return None
    host, port, protocol, method, obfs, b64pass = parts[:6]
    password = b64decode_safe(b64pass)
    qs = parse_qs(params)
    name = b64decode_safe(_query_get(qs, "remarks", ""))
    return {
        "type": "ssr",
        "name": name or "ssr",
        "server": host,
        "port": safe_int(port),
        "method": method,
        "password": password,
        "protocol": protocol,
        "obfs": obfs,
        "obfs_param": _query_get(qs, "obfsparam", ""),
        "protocol_param": _query_get(qs, "protoparam", ""),
        "raw": link,
    }


# ---------------------------------------------------------------------------
# 去重 + 命名
# ---------------------------------------------------------------------------
def dedup_and_name(nodes):
    seen = set()
    used_names = set()
    result = []
    for n in nodes:
        if not n or not n.get("server") or not n.get("port"):
            continue
        key = (n["type"], n["server"], n["port"])
        if key in seen:
            continue
        seen.add(key)
        n["name"] = unique_name(n.get("name") or n["type"], used_names)
        result.append(n)
    return result


# ---------------------------------------------------------------------------
# 可选: TCP 连通性测试
# ---------------------------------------------------------------------------
def tcp_test(node, timeout=3):
    try:
        with socket.create_connection((node["server"], node["port"]), timeout=timeout):
            return True
    except Exception:
        return False


# ---------------------------------------------------------------------------
# 输出 1: Clash YAML
# ---------------------------------------------------------------------------
def to_clash(nodes):
    proxies = []
    for n in nodes:
        t = n["type"]
        p = {"name": n["name"], "type": t, "server": n["server"], "port": n["port"]}
        if t == "vmess":
            p.update({
                "uuid": n["uuid"], "alterId": n["alterId"],
                "cipher": n["cipher"], "network": n["network"],
                "udp": True,
            })
            _fill_ws(p, n)
            _fill_tls(p, n)
        elif t == "vless":
            p.update({
                "uuid": n["uuid"], "network": n["network"], "udp": True,
            })
            if n.get("flow"):
                p["flow"] = n["flow"]
            _fill_ws(p, n)
            _fill_tls(p, n)
        elif t == "ss":
            p.update({"cipher": n["method"], "password": n["password"], "udp": True})
        elif t == "trojan":
            p.update({"password": n["password"], "sni": n["sni"] or n["server"], "udp": True})
            _fill_ws(p, n)
        elif t == "ssr":
            p.update({
                "cipher": n["method"], "password": n["password"],
                "protocol": n["protocol"], "obfs": n["obfs"],
                "protocol-param": n.get("protocol_param", ""),
                "obfs-param": n.get("obfs_param", ""), "udp": True,
            })
        else:
            continue
        proxies.append(p)

    names = [p["name"] for p in proxies]
    config = {
        "proxies": proxies,
        "proxy-groups": [{
            "name": "PROXY",
            "type": "select",
            "proxies": ["AUTO"] + names,
        }, {
            "name": "AUTO",
            "type": "url-test",
            "url": "http://www.gstatic.com/generate_204",
            "interval": 300,
            "proxies": names,
        }],
        "rules": [
            "GEOIP,CN,DIRECT",
            "MATCH,PROXY",
        ],
    }
    return yaml.dump(config, allow_unicode=True, sort_keys=False, default_flow_style=False)


def _fill_ws(p, n):
    if n.get("network") == "ws":
        p["ws-opts"] = {"path": n.get("path", "/")}
        if n.get("host"):
            p["ws-opts"]["headers"] = {"Host": n["host"]}


def _fill_tls(p, n):
    if n.get("tls"):
        p["tls"] = True
        if n.get("sni"):
            p["servername"] = n["sni"]
        p["skip-cert-verify"] = True


# ---------------------------------------------------------------------------
# 输出 2: V2Ray base64 订阅
# ---------------------------------------------------------------------------
def to_v2ray_base64(nodes):
    links = [n["raw"] for n in nodes if n.get("raw")]
    joined = "\n".join(links)
    return base64.b64encode(joined.encode("utf-8")).decode("ascii")


# ---------------------------------------------------------------------------
# 输出 3: sing-box JSON
# ---------------------------------------------------------------------------
def to_singbox(nodes):
    outbounds = []
    for n in nodes:
        t = n["type"]
        ob = {"tag": n["name"], "server": n["server"], "server_port": n["port"]}
        if t == "vmess":
            ob["type"] = "vmess"
            ob["uuid"] = n["uuid"]
            ob["alter_id"] = n["alterId"]
            ob["security"] = n["cipher"]
            _sb_transport(ob, n)
            _sb_tls(ob, n)
        elif t == "vless":
            ob["type"] = "vless"
            ob["uuid"] = n["uuid"]
            if n.get("flow"):
                ob["flow"] = n["flow"]
            _sb_transport(ob, n)
            _sb_tls(ob, n)
        elif t == "ss":
            ob["type"] = "shadowsocks"
            ob["method"] = n["method"]
            ob["password"] = n["password"]
        elif t == "trojan":
            ob["type"] = "trojan"
            ob["password"] = n["password"]
            _sb_transport(ob, n)
            ob.setdefault("tls", {})
            ob["tls"]["enabled"] = True
            if n.get("sni"):
                ob["tls"]["server_name"] = n["sni"]
            ob["tls"]["insecure"] = True
        elif t == "ssr":
            # sing-box 较新版本才支持 ssr, 跳过以保证兼容
            continue
        else:
            continue
        outbounds.append(ob)

    tags = [o["tag"] for o in outbounds]
    config = {
        "outbounds": outbounds + [
            {"type": "selector", "tag": "PROXY", "outbounds": ["AUTO"] + tags, "default": "AUTO"},
            {"type": "urltest", "tag": "AUTO", "outbounds": tags,
             "url": "http://www.gstatic.com/generate_204", "interval": "5m"},
            {"type": "direct", "tag": "direct"},
            {"type": "block", "tag": "block"},
        ],
        "route": {
            "rules": [{"geoip": "cn", "outbound": "direct"}],
            "final": "PROXY",
        },
    }
    return json.dumps(config, ensure_ascii=False, indent=2)


def _sb_transport(ob, n):
    if n.get("network") == "ws":
        tr = {"type": "ws", "path": n.get("path", "/")}
        if n.get("host"):
            tr["headers"] = {"Host": n["host"]}
        ob["transport"] = tr


def _sb_tls(ob, n):
    if n.get("tls"):
        tls = {"enabled": True, "insecure": True}
        if n.get("sni"):
            tls["server_name"] = n["sni"]
        ob["tls"] = tls


# ---------------------------------------------------------------------------
# 主流程
# ---------------------------------------------------------------------------
def write_file(path, content):
    with open(path, "w", encoding="utf-8") as f:
        f.write(content)


# ---------------------------------------------------------------------------
# 生成 (一次性模式 与 --serve 刷新 共用)
# ---------------------------------------------------------------------------
def generate(outdir, no_fetch=False, limit=0, do_test=False):
    """抓取→解析→去重→限量→测试→写出三格式. 返回节点数 (0 表示无可用节点)."""
    import os
    os.makedirs(outdir, exist_ok=True)

    if no_fetch:
        try:
            with open(os.path.join(outdir, "nodes.txt"), encoding="utf-8") as f:
                links = [l.strip() for l in f if l.strip().startswith(SCHEMES)]
            print(f"从本地 nodes.txt 读取 {len(links)} 条链接")
        except FileNotFoundError:
            print("未找到 nodes.txt, 改为联网抓取")
            no_fetch = False
    if not no_fetch:
        links = fetch_all()
        write_file(os.path.join(outdir, "nodes.txt"), "\n".join(links) + "\n")
        print(f"\n共抓取 {len(links)} 条原始链接 (已存 nodes.txt)")

    nodes = [n for n in (parse_node(lk) for lk in links) if n]
    print(f"成功解析 {len(nodes)} 个节点")

    nodes = dedup_and_name(nodes)
    print(f"去重后 {len(nodes)} 个节点")

    if limit and len(nodes) > limit:
        nodes = nodes[:limit]
        print(f"按 --limit 截取为 {len(nodes)} 个")

    if do_test:
        print("进行 TCP 连通性测试 (每个 3s) ...")
        ok = []
        for i, n in enumerate(nodes, 1):
            sys.stdout.write(f"\r  [{i}/{len(nodes)}] {n['name'][:24]:24s}")
            sys.stdout.flush()
            if tcp_test(n):
                ok.append(n)
        print()
        print(f"可用节点 {len(ok)} / {len(nodes)}")
        nodes = ok

    if not nodes:
        return 0

    write_file(os.path.join(outdir, "clash.yaml"), to_clash(nodes))
    write_file(os.path.join(outdir, "v2ray.txt"), to_v2ray_base64(nodes))
    write_file(os.path.join(outdir, "singbox.json"), to_singbox(nodes))
    print(f"已写出 {len(nodes)} 个节点 -> clash.yaml / v2ray.txt / singbox.json")
    return len(nodes)


# ---------------------------------------------------------------------------
# 本地 HTTP 订阅服务 (手机直连: 扫码导入 / 一键刷新)
# ---------------------------------------------------------------------------
def get_lan_ips():
    """返回本机局域网 IPv4 列表 (用于手机访问)."""
    ips = []
    try:
        import subprocess
        out = subprocess.run(["hostname", "-I"], capture_output=True, text=True, timeout=3)
        for ip in out.stdout.split():
            if ":" not in ip:
                ips.append(ip)
    except Exception:
        pass
    try:
        s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        s.connect(("8.8.8.8", 80))
        ip = s.getsockname()[0]
        s.close()
        if ip not in ips:
            ips.insert(0, ip)
    except Exception:
        pass
    return ips or ["127.0.0.1"]


def make_qr_png_b64(data):
    """生成二维码 PNG 的 base64 字符串, 无 qrcode 库时返回 None。"""
    try:
        import qrcode
        import io
        qr = qrcode.QRCode(border=2, box_size=6)
        qr.add_data(data)
        qr.make(fit=True)
        buf = io.BytesIO()
        qr.make_image().save(buf, format="PNG")
        return base64.b64encode(buf.getvalue()).decode()
    except Exception:
        return None


HOMEPAGE_TPL = """<!doctype html><html lang="zh"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>免费节点订阅</title>
<style>
body{font-family:-apple-system,system-ui,sans-serif;background:#0f172a;color:#e2e8f0;margin:0;padding:20px;}
h1{font-size:20px;text-align:center;}
.sub{text-align:center;color:#94a3b8;font-size:13px;margin-bottom:16px;}
.cards{display:flex;flex-wrap:wrap;justify-content:center;gap:16px;max-width:900px;margin:0 auto;}
.card{background:#1e293b;border:1px solid #334155;border-radius:12px;padding:16px;width:260px;text-align:center;}
.t{font-weight:600;font-size:15px;color:#38bdf8;}
.client{font-size:12px;color:#64748b;margin:4px 0 10px;}
.url{width:100%;box-sizing:border-box;background:#0f172a;border:1px solid #334155;color:#a5b4fc;border-radius:6px;padding:6px 8px;font-size:11px;}
.qr{width:150px;height:150px;margin:12px auto 6px;display:block;background:#fff;padding:6px;border-radius:8px;}
.noqr{color:#475569;font-size:12px;margin:40px 0;}
.hint{font-size:11px;color:#64748b;}
.refresh{text-align:center;margin:24px auto;max-width:900px;}
a.btn{display:inline-block;background:#2563eb;color:#fff;text-decoration:none;padding:8px 16px;border-radius:8px;font-size:14px;}
.ips{text-align:center;color:#64748b;font-size:12px;margin-top:8px;}
</style></head><body>
<h1>📡 免费节点订阅</h1>
<div class="sub" id="status">节点数: __COUNT__ | <a href="/refresh" class="btn">🔄 立即刷新</a></div>
<div class="cards">__ROWS__</div>
<div class="refresh">
  <div class="ips">本机局域网地址: __IPS__ : __PORT__</div>
  <div class="ips" style="margin-top:8px">手机和电脑需在同一 Wi-Fi / 局域网。手机浏览器打开本页 → 用客户端扫码导入</div>
</div>
<script>
fetch('/status').then(r=>r.json()).then(d=>{
  var s='节点数: '+d.count+(d.refreshing?' (刷新中…)':'')+' | <a href="/refresh" class="btn">🔄 立即刷新</a>';
  document.getElementById('status').innerHTML=s;
});
</script>
</body></html>"""


def serve(port, outdir, limit=0, do_test=False):
    """启动 HTTP 订阅服务: /clash /v2ray /singbox /refresh /status /"""
    import os
    import threading
    from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
    from urllib.parse import urlparse

    state = {"refreshing": False, "last": 0, "count": 0}
    refresh_lock = threading.Lock()

    # 首次确保输出存在
    if not os.path.exists(os.path.join(outdir, "clash.yaml")):
        print("输出不存在, 先生成一次 ...")
        state["count"] = generate(outdir, no_fetch=False, limit=limit, do_test=do_test)
    else:
        try:
            data = yaml.safe_load(open(os.path.join(outdir, "clash.yaml"), encoding="utf-8"))
            state["count"] = len(data.get("proxies", [])) if data else 0
        except Exception:
            pass

    def do_refresh():
        if state["refreshing"]:
            return
        with refresh_lock:
            state["refreshing"] = True
        try:
            print("\n[refresh] 重新抓取 ...")
            state["count"] = generate(outdir, no_fetch=False, limit=limit, do_test=do_test)
            state["last"] = int(time.time())
            print(f"[refresh] 完成, {state['count']} 个节点\n")
        except Exception as e:
            print(f"[refresh] 失败: {e}")
        finally:
            state["refreshing"] = False

    SUBINFO = "upload=0; download=0; total=107374182400; expire=0"

    class Handler(BaseHTTPRequestHandler):
        server_version = "FreeNode/1.0"

        def log_message(self, fmt, *a):
            print(f"  {self.address_string()} {fmt % a}")

        def _send(self, body, ctype, code=200):
            self.send_response(code)
            self.send_header("Content-Type", ctype)
            self.send_header("Content-Length", str(len(body)))
            self.send_header("subscription-userinfo", SUBINFO)
            self.send_header("Access-Control-Allow-Origin", "*")
            self.end_headers()
            self.wfile.write(body)

        def _read(self, name):
            try:
                with open(os.path.join(outdir, name), "rb") as f:
                    return f.read()
            except FileNotFoundError:
                return None

        def do_GET(self):
            p = urlparse(self.path).path.rstrip("/") or "/"
            if p in ("/", "/index.html"):
                self._homepage()
            elif p == "/clash":
                b = self._read("clash.yaml")
                self._send(b, "application/x-yaml; charset=utf-8") if b else \
                    self._send("clash.yaml 不存在, 请先访问 /refresh".encode(),
                               "text/plain; charset=utf-8", 404)
            elif p in ("/v2ray", "/sub"):
                b = self._read("v2ray.txt")
                self._send(b, "text/plain; charset=utf-8") if b else \
                    self._send("v2ray.txt 不存在, 请先访问 /refresh".encode(),
                               "text/plain; charset=utf-8", 404)
            elif p == "/singbox":
                b = self._read("singbox.json")
                self._send(b, "application/json; charset=utf-8") if b else \
                    self._send("singbox.json 不存在, 请先访问 /refresh".encode(),
                               "text/plain; charset=utf-8", 404)
            elif p == "/refresh":
                threading.Thread(target=do_refresh, daemon=True).start()
                self._send(b'{"ok":true,"msg":"refreshing in background"}\n',
                           "application/json")
            elif p == "/status":
                info = {"count": state["count"], "refreshing": state["refreshing"],
                        "last": state["last"]}
                self._send((json.dumps(info) + "\n").encode(), "application/json")
            else:
                self._send(b"not found\n", "text/plain", 404)

        def _homepage(self):
            ips = get_lan_ips()
            base = f"http://{ips[0]}:{port}"
            rows = ""
            for label, path, client in [
                ("Clash / Mihomo", "/clash", "Clash 系 (Clash for Android / Stash / ClashX)"),
                ("V2Ray base64", "/v2ray", "Shadowrocket / v2rayNG / Qv2ray"),
                ("sing-box", "/singbox", "sing-box / SFI"),
            ]:
                url = base + path
                qr = make_qr_png_b64(url)
                qr_html = (f'<img class="qr" src="data:image/png;base64,{qr}"/>'
                           if qr else '<div class="noqr">二维码库不可用, 点链接复制</div>')
                rows += ('<div class="card"><div class="t">' + label + '</div>'
                         '<div class="client">' + client + '</div>'
                         '<input class="url" readonly value="' + url +
                         '" onclick="this.select()"/>' + qr_html +
                         '<div class="hint">客户端扫码导入, 或点链接复制</div></div>')
            html = (HOMEPAGE_TPL
                    .replace("__ROWS__", rows)
                    .replace("__COUNT__", str(state["count"]))
                    .replace("__IPS__", " / ".join(ips))
                    .replace("__PORT__", str(port)))
            self._send(html.encode("utf-8"), "text/html; charset=utf-8")

    ThreadingHTTPServer.allow_reuse_address = True
    server = ThreadingHTTPServer(("0.0.0.0", port), Handler)
    ips = get_lan_ips()
    print("\n" + "=" * 52, flush=True)
    print(" 📡 免费节点订阅服务已启动", flush=True)
    print("=" * 52, flush=True)
    for ip in ips:
        print(f"  Clash    : http://{ip}:{port}/clash", flush=True)
        print(f"  V2Ray    : http://{ip}:{port}/v2ray", flush=True)
        print(f"  sing-box : http://{ip}:{port}/singbox", flush=True)
        print(f"  首页/扫码 : http://{ip}:{port}/", flush=True)
        print("  " + "-" * 46, flush=True)
    print("  手机浏览器打开「首页」→ 用客户端扫二维码导入", flush=True)
    print("  浏览器点「🔄 立即刷新」可重新抓取节点", flush=True)
    print("  Ctrl+C 停止", flush=True)
    print("=" * 52 + "\n", flush=True)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\n已停止", flush=True)
        server.shutdown()


def main():
    ap = argparse.ArgumentParser(description="免费节点聚合工具")
    ap.add_argument("--test", action="store_true", help="TCP 连通性测试, 过滤不可用节点")
    ap.add_argument("--no-fetch", action="store_true", help="不联网, 复用 output/nodes.txt")
    ap.add_argument("--limit", type=int, default=0, help="最多保留的节点数 (0=不限)")
    ap.add_argument("--out", default="output", help="输出目录")
    ap.add_argument("--serve", action="store_true", help="启动本地 HTTP 订阅服务 (手机直连)")
    ap.add_argument("--port", type=int, default=8888, help="HTTP 服务端口 (默认 8888)")
    args = ap.parse_args()

    outdir = args.out

    if args.serve:
        serve(args.port, outdir, limit=args.limit, do_test=args.test)
        return

    count = generate(outdir, no_fetch=args.no_fetch, limit=args.limit, do_test=args.test)
    if not count:
        sys.exit("没有可用节点, 退出")

    print("\n=== 完成 ===")
    print(f"节点数: {count}")
    print(f"  Clash YAML  : {outdir}/clash.yaml")
    print(f"  V2Ray base64: {outdir}/v2ray.txt")
    print(f"  sing-box JSON:{outdir}/singbox.json")
    print("\n客户端导入:")
    print("  Clash/Mihomo:  导入 clash.yaml  或作为本地文件订阅")
    print("  V2RayN/Qv2ray: 订阅地址填 v2ray.txt 的本地路径, 或把内容贴入 base64 订阅")
    print("  sing-box:      导入 singbox.json")
    print("\n手机直连可用:  python3 freenode.py --serve")


if __name__ == "__main__":
    main()
