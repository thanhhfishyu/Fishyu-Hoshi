"""Chạy một đoạn Python trợ lý viết (bạn đã bấm Cho phép) — bản exe dùng chính FishyuHoshi.exe nên không cần cài Python.

    FishyuHoshi.exe --run-script <script.py> <output.txt>
    python -X utf8 script_runner.py <script.py> <output.txt>

Mọi thứ đoạn code in ra (kể cả lỗi) được ghi vào output.txt để trợ lý đọc lại.
Thư viện có sẵn: thư viện chuẩn của Python, openpyxl (Excel), python-docx (Word), Pillow (ảnh).
"""
import sys


def _utf8_open():
    """open() mặc định đọc / ghi UTF-8 (tiếng Việt không lỗi phông) khi đoạn code quên ghi encoding."""
    import builtins
    import io
    real = io.open

    def open_utf8(file, mode="r", buffering=-1, encoding=None, *args, **kwargs):
        if encoding is None and "b" not in mode:
            encoding = "utf-8"
        return real(file, mode, buffering, encoding, *args, **kwargs)

    builtins.open = io.open = open_utf8


def main(argv) -> int:
    if len(argv) < 2:
        return 2
    import runpy
    import traceback
    script, out = argv[0], argv[1]
    f = open(out, "w", encoding="utf-8", buffering=1)
    sys.stdout = sys.stderr = f
    if not sys.flags.utf8_mode:
        _utf8_open()
    sys.argv = [script]
    code = 0
    try:
        runpy.run_path(script, run_name="__main__")
    except SystemExit as e:
        if isinstance(e.code, int):
            code = e.code
        elif e.code is not None:
            print(e.code)
            code = 1
    except BaseException:  # noqa: BLE001 — in lỗi cho trợ lý đọc
        traceback.print_exc()
        code = 1
    finally:
        f.flush()
        sys.stdout, sys.stderr = sys.__stdout__, sys.__stderr__
        f.close()
    return code


def _bundle_hint():  # pragma: no cover — không gọi; để PyInstaller gói kèm các thư viện đoạn code hay dùng
    import base64, calendar, collections, copy, csv, datetime, decimal, difflib, fnmatch, fractions  # noqa: F401, E401
    import functools, glob, gzip, hashlib, html, io, itertools, json, locale, math, operator  # noqa: F401, E401
    import pathlib, pprint, random, re, shutil, sqlite3, statistics, string, textwrap, time  # noqa: F401, E401
    import unicodedata, uuid, zipfile  # noqa: F401, E401
    import xml.etree.ElementTree  # noqa: F401
    import openpyxl, openpyxl.chart, openpyxl.styles, openpyxl.utils  # noqa: F401, E401
    import docx, docx.shared, docx.enum.text  # noqa: F401, E401
    import PIL.Image, PIL.ImageDraw, PIL.ImageFont  # noqa: F401, E401


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
