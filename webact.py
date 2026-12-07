"""Thực hiện thao tác của trợ lý bên trong trình duyệt riêng (browser.py) — không đụng chuột / bàn phím thật.

Mỗi thao tác chạy trên luồng của trình duyệt (session.call). Bấm theo id phần tử (ổn định nhất) hoặc theo toạ độ
0–1000 trên ảnh. Kéo thả xong mà trang không đổi gì thì thử thả quanh đích và nhớ chỗ lệch cho trang đó (dragmem).
"""
from __future__ import annotations

import time

import actions
import browser as br


class WebExecutor:
    def __init__(self, session: br.BrowserSession, log, stop_event, drag_memory=None, coord_mode: str = "normal",
                 fast: bool = False):
        self.s = session
        self.log = log
        self.stop = stop_event
        self.drag_memory = drag_memory
        self.coord_mode = coord_mode
        self.fast = fast
        self.snap: br.Snapshot | None = None
        self.elements: dict[int, br.Element] = {}
        self.image_size: tuple[int, int] | None = None      # ảnh gửi AI (đã thu nhỏ)
        self.marks: list[tuple[str, float, float]] = []      # chỗ vừa bấm (CSS px) → vòng đỏ trên ảnh bước sau
        self.notes: list[str] = []
        self.navigated = False                              # thao tác vừa rồi làm đổi trang / tab

    # ------------------------------------------------------------ trạng thái trang
    def observe(self) -> br.Snapshot:
        self.snap = self.s.snapshot()
        self.elements = {e.id: e for e in self.snap.elements}
        return self.snap

    def _check(self):
        if self.stop.is_set():
            raise actions.Stopped()

    def _sleep(self, seconds: float):
        end = time.time() + seconds
        while time.time() < end:
            self._check()
            time.sleep(min(0.05, max(0.0, end - time.time())))

    def _size(self) -> tuple[int, int]:
        return self.snap.size if self.snap else (br.WINDOW[0], br.WINDOW[1] - 110)

    def to_css(self, x, y) -> tuple[float, float]:
        """Toạ độ 0–1000 trên ảnh → CSS px của trang (theo cách viết toạ độ của model)."""
        x, y = float(x), float(y)
        if self.coord_mode != "pixels" and actions.looks_like_pixels(x, y, self.image_size):
            self.coord_mode = "pixels"
            self.notes.append(f"note: ({x:g}, {y:g}) looked like pixel coordinates of the screenshot — converted. "
                              "Please use the 0-1000 scale.")
        x, y = actions.convert_coords(x, y, self.coord_mode, self.image_size)
        if not (0 <= x <= 1000 and 0 <= y <= 1000):
            raise actions.OutOfRegion(f"toạ độ ({x:g}, {y:g}) nằm ngoài trang")
        w, h = self._size()
        return x / 1000 * w, y / 1000 * h

    def _el(self, a: dict, key: str = "id") -> br.Element | None:
        v = a.get(key)
        if v is None or v == "":
            return None
        try:
            eid = int(v)
        except (TypeError, ValueError):
            raise ValueError(f"id phần tử không hợp lệ: {v}") from None
        e = self.elements.get(eid)
        if e is None:
            raise ValueError(f"không có phần tử [{eid}] trong danh sách mới nhất — xem lại danh sách")
        return e

    def _point(self, a: dict, kx="x", ky="y", kid="id") -> tuple[float, float, br.Element | None]:
        e = self._el(a, kid)
        if e is not None:
            x, y = e.center
            return x, y, e
        if (a.get(kx) is None or a.get(ky) is None) and kid == "id" and str(a.get("text") or "").strip() \
                and str(a.get("type", "")).lower() not in ("type", "set_text", "fill"):
            x, y = self.s.call(self._w_find_text, str(a["text"]).strip())
            return x, y, None
        if a.get(kx) is None or a.get(ky) is None:
            raise ValueError("cần id phần tử, chữ trên nút (text) hoặc toạ độ x, y")
        x, y = self.to_css(a[kx], a[ky])
        return x, y, None

    # ------------------------------------------------------------ các thao tác (chạy trên luồng trình duyệt)
    def _w_click(self, e, x, y, button="left", count=1) -> str:
        page = self.s._active()
        if e is not None and not e.disabled:
            try:
                self.s._locator(page, e).click(button=button, click_count=count, timeout=5000)
                return ""
            except Exception as err:  # noqa: BLE001 — bị che / không bấm được theo phần tử → bấm theo vị trí
                note = f"(element click failed: {str(err).splitlines()[0][:80]} — clicked its position)"
        else:
            note = ""
        page.mouse.click(x, y, button=button, click_count=count)
        return note

    def _w_find_text(self, text: str) -> tuple[float, float]:
        """Tâm của nút / link / chữ đang hiện có nội dung `text` (khi phần tử không có trong danh sách)."""
        page = self.s._active()
        w, h = self._size()
        for fr, _ox, _oy in self.s._frames(page):
            for loc in (fr.get_by_role("button", name=text), fr.get_by_role("link", name=text),
                        fr.get_by_text(text, exact=True), fr.get_by_text(text)):
                try:
                    n = min(loc.count(), 8)
                except Exception:  # noqa: BLE001
                    continue
                for i in range(n):
                    try:
                        box = loc.nth(i).bounding_box(timeout=1500)
                    except Exception:  # noqa: BLE001
                        continue
                    if box and box["width"] > 1 and 0 <= box["y"] + box["height"] / 2 <= h and \
                            0 <= box["x"] + box["width"] / 2 <= w:
                        return box["x"] + box["width"] / 2, box["y"] + box["height"] / 2
        raise ValueError(f'không thấy chữ "{text[:60]}" trên phần trang đang hiện — cuộn hoặc dùng id')

    def _w_fill(self, e, text: str, submit: bool) -> str:
        page = self.s._active()
        how = "fill"
        if e is not None:
            loc = self.s._locator(page, e)
            try:
                if e.kind == "select":
                    raise ValueError("select")
                loc.fill(text, timeout=5000)
            except Exception:  # noqa: BLE001 — không "fill" được (ô tự vẽ…) → bấm rồi gõ
                how = "typed"
                try:
                    loc.click(timeout=4000)
                except Exception:  # noqa: BLE001
                    page.mouse.click(*e.center)
                page.keyboard.press("Control+A")
                page.keyboard.insert_text(text)
        else:
            how = "typed"
            page.keyboard.insert_text(text)
        if submit:
            page.keyboard.press("Enter")
        return how

    def _w_select(self, e, option: str) -> str:
        page = self.s._active()
        loc = self.s._locator(page, e)
        if e.kind == "select":
            for kw in ({"label": option}, {"value": option}):
                try:
                    loc.select_option(**kw, timeout=4000)
                    return f'chọn "{option}"'
                except Exception:  # noqa: BLE001
                    continue
            # gần đúng: không phân biệt hoa thường / khoảng trắng
            for o in e.options:
                if o.strip().lower() == option.strip().lower() or option.strip().lower() in o.lower():
                    loc.select_option(label=o, timeout=4000)
                    return f'chọn "{o}"'
            raise ValueError(f'không có lựa chọn "{option}" (có: {" | ".join(e.options[:10])})')
        loc.click(timeout=5000)
        return "bấm chọn"

    def _w_press(self, key: str):
        self.s._active().keyboard.press(br.to_pw_key(key))

    def _w_scroll(self, x, y, dy):
        page = self.s._active()
        page.mouse.move(x, y)
        page.mouse.wheel(0, dy)

    def _w_drag_once(self, x1, y1, x2, y2):
        m = self.s._active().mouse
        m.move(x1, y1)
        m.down()
        m.move(x1 + 4, y1 + 3, steps=3)
        m.move(x2, y2, steps=18)
        m.move(x2 + 2, y2 + 1, steps=2)
        m.move(x2, y2, steps=2)
        time.sleep(0.15)
        m.up()

    def _w_spots(self, pts) -> list[bytes]:
        page = self.s._active()
        w, h = self._size()
        out = []
        for x, y in pts:
            left, top = max(0, x - 70), max(0, y - 70)
            clip = {"x": left, "y": top, "width": max(4, min(140, w - left)), "height": max(4, min(140, h - top))}
            out.append(page.screenshot(type="png", clip=clip, scale="css", animations="allow"))
        return out

    def _w_tab(self, op: str, index: int):
        pages = [p for p in self.s.ctx.pages if not p.is_closed()]
        if not 0 <= index < len(pages):
            raise ValueError(f"không có tab số {index}")
        if op == "switch":
            self.s.page = pages[index]
        elif op == "close":
            if len(pages) == 1:
                raise ValueError("không đóng tab cuối cùng")
            pages[index].close()
            self.s.page = [p for p in self.s.ctx.pages if not p.is_closed()][-1]

    def _w_nav(self, op: str):
        page = self.s._active()
        {"back": page.go_back, "forward": page.go_forward, "reload": page.reload}[op](
            wait_until="domcontentloaded", timeout=30000)

    # ------------------------------------------------------------ một thao tác của AI
    def run(self, a: dict) -> str:
        self._check()
        t = str(a.get("type", "")).strip().lower()
        call = self.s.call
        page_before = self.snap.url if self.snap else ""
        tabs_before = len(self.snap.tabs) if self.snap else 1
        if t in ("click", "double_click", "right_click", "click_element", "check"):
            x, y, e = self._point(a)
            note = call(self._w_click, e, x, y, "right" if t == "right_click" else "left",
                        2 if t == "double_click" else 1)
            self.marks.append(("click", x, y))
            what = (f'[{e.id}] {e.kind} "{e.name[:40]}"' if e else f'text "{a["text"][:40]}"'
                    if a.get("text") and a.get("x") is None else f"({a.get('x')},{a.get('y')})")
            out = f"{t} {what} {a.get('label', '') if not e else ''}".strip() + (f" {note}" if note else "")
        elif t in ("type", "set_text", "fill"):
            text = str(a.get("text", ""))
            e = self._el(a)
            if e is not None and e.password:
                raise ValueError("không gõ vào ô mật khẩu — hỏi người dùng")
            how = call(self._w_fill, e, text, bool(a.get("submit") or a.get("enter")))
            preview = text[:60].replace("\n", " ")
            target = f'[{e.id}] {e.kind} "{e.name[:30]}"' if e else "focused field"
            out = f'{how} {len(text)} chars into {target}: "{preview}{"…" if len(text) > 60 else ""}"'
            if a.get("submit") or a.get("enter"):
                out += " + Enter"
        elif t in ("select", "select_element", "select_option"):
            e = self._el(a)
            if e is None:
                raise ValueError("select cần id phần tử")
            out = f"[{e.id}] " + call(self._w_select, e, str(a.get("option") or a.get("text") or a.get("value") or ""))
        elif t == "key":
            call(self._w_press, str(a.get("key", "")))
            out = f"key {a.get('key')}"
        elif t == "scroll":
            if a.get("id") is not None or a.get("x") is not None:
                x, y, _e = self._point(a)
            else:
                w, h = self._size()
                x, y = w / 2, h / 2
            amount = max(1, min(int(a.get("amount", 3) or 3), 15))
            dy = (-1 if str(a.get("direction", "down")).lower() == "up" else 1) * amount * 120
            call(self._w_scroll, x, y, dy)
            out = f"scroll {a.get('direction', 'down')} x{amount}"
        elif t == "drag":
            out = self.drag(a)
        elif t in ("goto", "open_url", "navigate"):
            url = call(self.s._goto, str(a.get("url", "")), timeout=60)
            out = f"opened {url}"
        elif t in ("back", "forward", "reload"):
            call(self._w_nav, t, timeout=40)
            out = t
        elif t in ("switch_tab", "close_tab"):
            call(self._w_tab, "switch" if t == "switch_tab" else "close", int(a.get("index", 0)))
            out = f"{t} {a.get('index')}"
        elif t == "wait":
            s = max(0.0, min(float(a.get("seconds", 1)), 30.0))
            self._sleep(s)
            out = f"wait {s:.0f}s"
        elif t in ("read_page", "read_text"):
            text = call(self.s._page_text, int(a.get("limit", 6000) or 6000))
            out = "PAGE TEXT:\n" + (text or "(empty)")
        else:
            raise ValueError(f"không biết thao tác '{t}'")
        self._check()
        try:
            url, tabs = self.s.call(self._w_after, 150 if self.fast else 350, timeout=15)
            self.navigated = url != page_before or tabs != tabs_before
        except Exception:  # noqa: BLE001
            self.navigated = True
        return out

    def _w_after(self, ms: int) -> tuple[str, int]:
        """Chờ trang phản ứng (và nhận tab mới nếu có), trả về địa chỉ trang đang làm."""
        self.s.pump(ms)
        return self.s._active().url, len([p for p in self.s.ctx.pages if not p.is_closed()])

    # ------------------------------------------------------------ kéo thả có thử lại
    def drag(self, a: dict) -> str:
        x1, y1, e1 = self._point(a, "x", "y", "id" if a.get("id") is not None else "from_id")
        if a.get("to_id") is not None:
            e2 = self._el(a, "to_id")
            x2, y2 = e2.center
        else:
            tx = a.get("to_x", a.get("x2"))
            ty = a.get("to_y", a.get("y2"))
            if tx is None or ty is None:
                raise ValueError("drag cần to_id hoặc to_x, to_y")
            x2, y2 = self.to_css(tx, ty)
            e2 = None
        self.marks += [("from", x1, y1), ("to", x2, y2)]
        key = "web|" + br.site_of(self.snap.url if self.snap else "")
        mem = self.drag_memory
        learned = mem.offset(key) if mem else None
        tries = mem.candidates(key) if mem else [(0, 0)]
        w, h = self._size()
        label = (f'[{e1.id}] "{e1.name[:25]}"' if e1 else f"({a.get('x')},{a.get('y')})") + " → " + \
                (f'[{e2.id}] "{e2.name[:25]}"' if e2 else f"({a.get('to_x')},{a.get('to_y')})")
        for i, (dx, dy) in enumerate(tries):
            self._check()
            tx, ty = min(max(x2 + dx, 1), w - 2), min(max(y2 + dy, 1), h - 2)
            before = self.s.call(self._w_spots, [(x1, y1), (x2, y2)])
            self.s.call(self._w_drag_once, x1, y1, tx, ty)
            self._sleep(0.35)
            after = self.s.call(self._w_spots, [(x1, y1), (x2, y2)])
            if before != after and self._really_changed(before, after):
                off = (round(tx - x2), round(ty - y2))
                if mem and off != (learned or (0, 0)):
                    mem.remember(key, *off)
                if off != (0, 0):
                    self.marks[-1] = ("to", tx, ty)
                    self.log(f"   ✓ thả trúng khi lệch ({off[0]:+d}, {off[1]:+d}) px — đã nhớ cho {key}")
                    return (f"drag {label} — the drop only took effect {off[0]:+d},{off[1]:+d} px from the target "
                            "(retried around it; remembered for this site)")
                return f"drag {label}"
            if mem is None:
                break
            if i + 1 < len(tries):
                self.log(f"   ↻ thả chưa ăn — thả lại lệch ({tries[i + 1][0]:+d}, {tries[i + 1][1]:+d}) px")
        return (f"drag {label} — the drop had NO visible effect after {len(tries)} tries around the target; "
                "check the target, or click the item then click the target")

    @staticmethod
    def _really_changed(before: list[bytes], after: list[bytes]) -> bool:
        import io

        from PIL import Image

        import capture
        for b, a in zip(before, after):
            ib, ia = Image.open(io.BytesIO(b)), Image.open(io.BytesIO(a))
            if capture.diff_pixels(ib, ia) >= 25:
                return True
        return False
