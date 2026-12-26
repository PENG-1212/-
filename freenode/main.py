# -*- coding: utf-8 -*-
"""
Android 入口 (Kivy)
==================
在手机上直接运行免费节点聚合 + 订阅服务:
  - 点击「启动服务」→ 后台抓取节点并开启本地 HTTP 订阅服务
  - 手机上的 Clash for Android / v2rayNG 等客户端添加订阅:
        Clash   : http://127.0.0.1:8888/clash
        V2Ray   : http://127.0.0.1:8888/v2ray
        sing-box: http://127.0.0.1:8888/singbox
  - 同一 Wi-Fi 下的其他设备可用局域网地址访问
"""

import os
import sys
import threading

os.environ.setdefault("KIVY_NO_ARGS", "1")

from kivy.app import App
from kivy.clock import Clock
from kivy.core.clipboard import Clipboard
from kivy.core.text import LabelBase
from kivy.metrics import dp, sp
from kivy.uix.boxlayout import BoxLayout
from kivy.uix.button import Button
from kivy.uix.label import Label
from kivy.uix.scrollview import ScrollView

import freenode

PORT = 8888
FONT = "CJK"


def register_cjk_font():
    """注册中文字体: 优先用打包字体, 其次用 Android 系统字体。"""
    here = os.path.dirname(os.path.abspath(__file__))
    candidates = [
        os.path.join(here, "fonts", "wqy-microhei.ttc"),
        os.path.join(here, "fonts", "NotoSansSC-Regular.otf"),
        "/system/fonts/NotoSansCJK-Regular.ttc",
        "/system/fonts/NotoSansSC-Regular.otf",
        "/system/fonts/DroidSansFallback.ttf",
        "/system/fonts/NotoSansCJKsc-Regular.otf",
    ]
    for path in candidates:
        if os.path.exists(path):
            try:
                LabelBase.register(name="CJK", fn_regular=path)
                return True
            except Exception:
                continue
    return False


class Root(BoxLayout):
    def __init__(self, **kw):
        super().__init__(orientation="vertical", padding=dp(14), spacing=dp(10), **kw)
        self.running = False
        self.font = FONT if register_cjk_font() else "Roboto"

        scroll = ScrollView(size_hint=(1, 1), do_scroll_x=False)
        box = BoxLayout(orientation="vertical", spacing=dp(10), padding=(0, 0, 0, dp(10)),
                        size_hint_y=None)
        box.bind(minimum_height=box.setter("height"))

        box.add_widget(Label(
            text="免费节点订阅", font_name=self.font, font_size=sp(24), bold=True,
            color=(0.22, 0.74, 0.97, 1), size_hint_y=None, height=dp(46)))

        self.status = Label(
            text="状态: 未启动", font_name=self.font, font_size=sp(15),
            color=(0.58, 0.65, 0.75, 1), size_hint_y=None, height=dp(30))
        box.add_widget(self.status)

        self.btn = Button(
            text="启动服务", font_name=self.font, font_size=sp(18),
            size_hint_y=None, height=dp(56),
            background_color=(0.15, 0.39, 0.92, 1))
        self.btn.bind(on_release=self.toggle)
        box.add_widget(self.btn)

        self.urls = {}
        for label, tip, path in [
            ("Clash", "Clash for Android / Stash", "/clash"),
            ("V2Ray", "v2rayNG / Shadowrocket", "/v2ray"),
            ("sing-box", "sing-box / SFI", "/singbox"),
        ]:
            row = BoxLayout(size_hint_y=None, height=dp(52), spacing=dp(8))
            url = f"http://127.0.0.1:{PORT}{path}"
            row.add_widget(Button(
                text=f"复制 {label}", font_name=self.font, font_size=sp(13),
                size_hint_x=None, width=dp(96),
                background_color=(0.13, 0.17, 0.23, 1),
                on_release=lambda *_, u=url, l=label: self.copy(u, l)))
            info = Label(
                text=f"{url}\n{tip}", font_name=self.font, font_size=sp(12),
                color=(0.65, 0.71, 0.82, 1), halign="left", valign="middle")
            info.bind(size=lambda w, *_: setattr(w, "text_size", (w.width, None)))
            row.add_widget(info)
            self.urls[label] = url
            box.add_widget(row)

        self.hint = Label(
            text="在客户端「添加订阅」里粘贴上面的地址即可。\n"
                 "同一 Wi-Fi 的其他设备: 打开下面的网页地址扫码导入。",
            font_name=self.font, font_size=sp(12), color=(0.45, 0.51, 0.61, 1),
            size_hint_y=None, height=dp(56))
        self.hint.bind(size=lambda w, *_: setattr(w, "text_size", (w.width, None)))
        box.add_widget(self.hint)

        self.web = Label(
            text="", font_name=self.font, font_size=sp(12),
            color=(0.35, 0.71, 0.97, 1), size_hint_y=None, height=dp(46))
        self.web.bind(size=lambda w, *_: setattr(w, "text_size", (w.width, None)))
        box.add_widget(self.web)

        self.log = Label(
            text="", font_name=self.font, font_size=sp(11),
            color=(0.36, 0.42, 0.5, 1), halign="left", valign="top",
            size_hint_y=None, height=dp(120))
        self.log.bind(size=lambda w, *_: setattr(w, "text_size", (w.width, None)))
        self.log.bind(texture_size=lambda w, *_: setattr(w, "height", w.texture_size[1]))
        box.add_widget(self.log)

        scroll.add_widget(box)
        self.add_widget(scroll)

        self._logs = []
        Clock.schedule_interval(self._poll, 1.0)

    # ---------------------------------------------------------------- 日志
    def add_log(self, msg):
        self._logs.append(msg)
        self._logs = self._logs[-8:]
        self.log.text = "\n".join(self._logs)

    def copy(self, url, label):
        try:
            Clipboard.copy(url)
            self.add_log(f"已复制 {label} 地址")
        except Exception as e:
            self.add_log(f"复制失败: {e}")

    # ---------------------------------------------------------------- 控制
    def toggle(self, *_):
        if not self.running:
            self.start()
        else:
            self.stop()

    def start(self):
        self.running = True
        self.btn.text = "停止服务"
        self.btn.background_color = (0.55, 0.17, 0.17, 1)
        self.btn.disabled = True
        self.status.text = "状态: 正在抓取节点 (首次需 10-60 秒)…"
        app = App.get_running_app()
        self.outdir = os.path.join(app.user_data_dir, "output")
        self.add_log(f"输出目录: {self.outdir}")
        threading.Thread(target=self._serve, daemon=True).start()
        Clock.schedule_once(lambda *_: setattr(self.btn, "disabled", False), 1.5)

    def _serve(self):
        try:
            freenode.serve(PORT, self.outdir)
        except OSError as e:
            self.add_log(f"端口 {PORT} 启动失败: {e}")
            Clock.schedule_once(lambda *_: self._reset())
        except Exception as e:
            self.add_log(f"启动异常: {e!r}")
            Clock.schedule_once(lambda *_: self._reset())

    def stop(self):
        if freenode.stop_server():
            self.add_log("服务已停止")
        self._reset()

    def _reset(self):
        self.running = False
        self.btn.text = "启动服务"
        self.btn.background_color = (0.15, 0.39, 0.92, 1)
        self.btn.disabled = False
        self.status.text = "状态: 未启动"
        self.web.text = ""

    # ---------------------------------------------------------------- 轮询
    def _poll(self, _dt):
        if not getattr(self, "running", False):
            return
        if getattr(freenode, "_SERVER", None) is None:
            return
        try:
            import json as _json
            import urllib.request as _req
            with _req.urlopen(f"http://127.0.0.1:{PORT}/status", timeout=2) as r:
                info = _json.loads(r.read().decode())
        except Exception:
            return
        if info.get("refreshing"):
            self.status.text = "状态: 正在刷新节点…"
        else:
            self.status.text = f"状态: 运行中 (节点 {info.get('count', 0)})"
        ips = [ip for ip in freenode.get_lan_ips() if not ip.startswith("127.")]
        if ips:
            self.web.text = f"其他设备访问: http://{ips[0]}:{PORT}/"


class FreeNodeApp(App):
    def build(self):
        self.title = "免费节点"
        return Root()

    def on_pause(self):
        return True

    def on_stop(self):
        freenode.stop_server()


if __name__ == "__main__":
    FreeNodeApp().run()
