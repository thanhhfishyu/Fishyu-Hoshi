"""Tạo assets/fishyu.ico (icon của file exe) từ nhân vật mặc định. Chạy: python tools/make_icon.py"""
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

import mascot  # noqa: E402

out = os.path.join(ROOT, "assets", "fishyu.ico")
os.makedirs(os.path.dirname(out), exist_ok=True)
mascot.app_icon(256).save(out, sizes=[(16, 16), (24, 24), (32, 32), (48, 48), (64, 64), (128, 128), (256, 256)])
mascot.app_icon(256).save(os.path.join(ROOT, "assets", "fishyu.png"))
print(out)
