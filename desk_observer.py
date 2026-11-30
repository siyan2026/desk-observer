# -*- coding: utf-8 -*-
"""桌面观察日志（Windows 专用）

每隔几秒记一次当前前台窗口的应用名和标题，只在内容变化时落盘。
全部数据只写在本地，代码里没有任何联网逻辑。

用法：
  python desk_observer.py           一直记录
  python desk_observer.py --once    只采样一次，打印出来，用于自检
  python desk_observer.py --stats   统计今天各应用占用的时长
"""
import ctypes
from ctypes import wintypes
import json
import os
import sys
import time
from datetime import datetime

if os.name != "nt":
    print("这个脚本只在 Windows 上跑。")
    sys.exit(1)

user32 = ctypes.WinDLL("user32", use_last_error=True)
kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)

PROCESS_QUERY_LIMITED_INFORMATION = 0x1000
BASE = os.path.join(os.path.expanduser("~"), "Doubao", "观察日志")
CONF = os.path.join(os.path.dirname(os.path.abspath(__file__)), "config.json")

DEFAULT_CONF = {
    "间隔秒": 15,
    "隐藏标题的应用": [
        "1Password.exe", "KeePass.exe", "Bitwarden.exe",
        "支付宝.exe", "Alipay.exe", "银行", "银行客户端"
    ],
    "忽略的应用": ["LockApp.exe", "ApplicationFrameHost.exe"]
}


def load_conf():
    conf = dict(DEFAULT_CONF)
    if os.path.exists(CONF):
        try:
            with open(CONF, encoding="utf-8") as f:
                conf.update(json.load(f))
        except Exception as e:
            print("配置读取失败，用默认值：", e)
    return conf


def active_window():
    """返回 (hwnd, 标题, pid)"""
    hwnd = user32.GetForegroundWindow()
    if not hwnd:
        return 0, "", 0
    buf = ctypes.create_unicode_buffer(1024)
    user32.GetWindowTextW(hwnd, buf, 1024)
    pid = wintypes.DWORD(0)
    user32.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
    return hwnd, buf.value, pid.value


def process_name(pid):
    """由 pid 取可执行文件名"""
    if not pid:
        return ""
    h = kernel32.OpenProcess(PROCESS_QUERY_LIMITED_INFORMATION, False, pid)
    if not h:
        return ""
    try:
        size = wintypes.DWORD(1024)
        buf = ctypes.create_unicode_buffer(1024)
        if kernel32.QueryFullProcessImageNameW(h, 0, buf, ctypes.byref(size)):
            return os.path.basename(buf.value)
        return ""
    finally:
        kernel32.CloseHandle(h)


def sample(conf):
    _, title, pid = active_window()
    app = process_name(pid)
    if app in conf.get("忽略的应用", []):
        return None
    for key in conf.get("隐藏标题的应用", []):
        if key and (key.lower() in app.lower() or key in title):
            title = "[已隐藏]"
            break
    return {"应用": app or "unknown", "标题": title}


def log_line(obj):
    os.makedirs(BASE, exist_ok=True)
    day = datetime.now().strftime("%Y-%m-%d")
    path = os.path.join(BASE, day + ".jsonl")
    with open(path, "a", encoding="utf-8") as f:
        f.write(json.dumps(obj, ensure_ascii=False) + "\n")
    return path


def stats():
    day = datetime.now().strftime("%Y-%m-%d")
    path = os.path.join(BASE, day + ".jsonl")
    if not os.path.exists(path):
        print("今天还没有记录。")
        return
    rows = []
    with open(path, encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if line:
                rows.append(json.loads(line))
    total = {}
    for i, r in enumerate(rows):
        t = datetime.fromisoformat(r["时间"])
        nxt = datetime.fromisoformat(rows[i + 1]["时间"]) if i + 1 < len(rows) else datetime.now()
        sec = min((nxt - t).total_seconds(), 3600)
        total[r["应用"]] = total.get(r["应用"], 0) + sec
    for app, sec in sorted(total.items(), key=lambda x: -x[1])[:15]:
        print(f"{app:<28} {int(sec) // 60:>4} 分钟")


def main():
    conf = load_conf()
    if "--once" in sys.argv:
        print(json.dumps(sample(conf), ensure_ascii=False))
        return
    if "--stats" in sys.argv:
        stats()
        return
    interval = int(conf.get("间隔秒", 15))
    last = None
    print("开始记录，间隔", interval, "秒。日志目录：", BASE)
    while True:
        try:
            cur = sample(conf)
            if cur and cur != last:
                cur["时间"] = datetime.now().replace(microsecond=0).isoformat()
                log_line(cur)
                last = cur
        except Exception as e:
            print("采样出错：", e)
        time.sleep(interval)


if __name__ == "__main__":
    main()
