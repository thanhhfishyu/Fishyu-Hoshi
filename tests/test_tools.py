"""Kiểm tra chế độ Làm với file: công cụ đọc / sửa, sao lưu & khôi phục, chạy code, vòng lặp của trợ lý."""
from __future__ import annotations

import json
import os
import shutil
import sys
import tempfile
import threading
import time
import unittest
from unittest import mock

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

_DATA = tempfile.mkdtemp(prefix="fishyu-tools-")
os.environ["APPDATA"] = _DATA

import filetools  # noqa: E402
import tasks  # noqa: E402
from config import Config  # noqa: E402
from filetools import ToolError, Workspace  # noqa: E402


def make_folder() -> str:
    d = tempfile.mkdtemp(prefix="ws-")
    with open(os.path.join(d, "ghi_chu.txt"), "w", encoding="utf-8") as f:
        f.write("Dòng một\nGiá: 100\nDòng ba\n")
    os.makedirs(os.path.join(d, "du_lieu"))
    with open(os.path.join(d, "du_lieu", "ban_hang.csv"), "w", encoding="utf-8") as f:
        f.write("ten,so_luong,don_gia\nBút,3,5000\nVở,2,12000\n")
    import openpyxl
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = "Bán hàng"
    ws.append(["Tên", "SL", "Giá", "Thành tiền"])
    ws.append(["Bút", 3, 5000, "=B2*C2"])
    ws.append(["Vở", 2, 12000, "=B3*C3"])
    wb.save(os.path.join(d, "bang.xlsx"))
    import docx
    doc = docx.Document()
    doc.add_heading("Báo cáo tuần", 1)
    doc.add_paragraph("Doanh thu tăng nhẹ.")
    t = doc.add_table(rows=2, cols=2)
    t.cell(0, 0).text, t.cell(0, 1).text = "Mục", "Giá trị"
    t.cell(1, 0).text, t.cell(1, 1).text = "Đơn", "42"
    doc.save(os.path.join(d, "bao_cao.docx"))
    return d


class ReadTests(unittest.TestCase):
    def setUp(self):
        self.dir = make_folder()
        self.ws = Workspace(self.dir, "thử", backup_root=os.path.join(_DATA, "bk"))

    def tearDown(self):
        shutil.rmtree(self.dir, ignore_errors=True)

    def test_paths_outside_workspace_are_refused(self):
        for bad in ("../x.txt", os.path.dirname(self.dir), "du_lieu/../../x"):
            with self.assertRaises(ToolError):
                self.ws.resolve(bad)
        self.assertEqual(self.ws.rel(self.ws.resolve("du_lieu/ban_hang.csv")), "du_lieu/ban_hang.csv")

    def test_list_and_read_text(self):
        listing = self.ws.list_dir(".", 2)
        self.assertIn("du_lieu/", listing)
        self.assertIn("ban_hang.csv", listing)
        out = self.ws.read_file("ghi_chu.txt", start=2, lines=1)
        self.assertIn("2\tGiá: 100", out)
        self.assertNotIn("Dòng ba", out)
        self.assertIn('"start": 3', out)

    def test_read_excel_shows_formulas_and_cells(self):
        out = self.ws.read_file("bang.xlsx")
        self.assertIn("Bán hàng", out)
        self.assertIn("A2: Bút", out)
        self.assertIn("D2: =B2*C2", out)   # công thức (openpyxl không tính → "chưa tính")

    def test_read_word(self):
        out = self.ws.read_file("bao_cao.docx")
        self.assertIn("# Báo cáo tuần", out)
        self.assertIn("Doanh thu tăng nhẹ.", out)
        self.assertIn("Đơn | 42", out)

    def test_search_text_excel_word(self):
        self.assertIn("ghi_chu.txt:2", self.ws.search("giá"))
        self.assertIn("bang.xlsx [Bán hàng!A3]", self.ws.search("Vở", glob="*.xlsx"))
        self.assertIn("bao_cao.docx [p", self.ws.search("doanh thu"))
        self.assertIn("không tìm thấy", self.ws.search("zzzz"))


class ChangeTests(unittest.TestCase):
    def setUp(self):
        self.dir = make_folder()
        self.bk = tempfile.mkdtemp(prefix="bk-")
        self.ws = Workspace(self.dir, "Sửa ghi chú", backup_root=self.bk)

    def tearDown(self):
        shutil.rmtree(self.dir, ignore_errors=True)
        shutil.rmtree(self.bk, ignore_errors=True)

    def test_edit_needs_unique_match_and_shows_diff(self):
        with self.assertRaises(ToolError):
            self.ws.propose_edit("ghi_chu.txt", "Dòng", "X")          # 2 chỗ
        with self.assertRaises(ToolError):
            self.ws.propose_edit("ghi_chu.txt", "không có", "X")
        ch = self.ws.propose_edit("ghi_chu.txt", "Giá: 100", "Giá: 120")
        self.assertIn("-Giá: 100", ch.preview)
        self.assertIn("+Giá: 120", ch.preview)
        # chưa duyệt thì chưa đổi gì
        with open(os.path.join(self.dir, "ghi_chu.txt"), encoding="utf-8") as f:
            self.assertIn("Giá: 100", f.read())
        self.assertIn("đã sửa ghi_chu.txt", self.ws.apply(ch))
        with open(os.path.join(self.dir, "ghi_chu.txt"), encoding="utf-8") as f:
            self.assertEqual(f.read(), "Dòng một\nGiá: 120\nDòng ba\n")
        self.assertEqual(self.ws.modified, ["ghi_chu.txt"])

    def test_write_refuses_office_files_and_detects_concurrent_edit(self):
        with self.assertRaises(ToolError):
            self.ws.propose_write("bang.xlsx", "x")
        ch = self.ws.propose_write("ghi_chu.txt", "mới")
        with open(os.path.join(self.dir, "ghi_chu.txt"), "w", encoding="utf-8") as f:
            f.write("người dùng vừa sửa")
        with self.assertRaises(ToolError):
            self.ws.apply(ch)

    def test_new_csv_gets_bom_for_excel(self):
        ch = self.ws.propose_write("out/ket_qua.csv", "a,b\n1,2\n")
        self.assertEqual(ch.title, "Tạo file mới out/ket_qua.csv")
        self.ws.apply(ch)
        with open(os.path.join(self.dir, "out", "ket_qua.csv"), "rb") as f:
            self.assertTrue(f.read().startswith(b"\xef\xbb\xbf"))
        self.assertEqual(self.ws.created, ["out/ket_qua.csv"])

    def test_backup_once_then_restore(self):
        self.ws.apply(self.ws.propose_edit("ghi_chu.txt", "Giá: 100", "Giá: 999"))
        self.ws.apply(self.ws.propose_write("moi.txt", "file mới"))
        first = self.ws.backup_dir
        self.assertTrue(os.path.isfile(os.path.join(first, "files", "ghi_chu.txt")))
        self.ws.apply(self.ws.propose_write("moi2.txt", "x"))
        self.assertEqual(self.ws.backup_dir, first)                  # chỉ sao lưu một lần mỗi lượt làm
        info = filetools.backup_info(first)
        self.assertEqual(sorted(info["created_files"]), ["moi.txt", "moi2.txt"])
        msg = filetools.restore(first)
        self.assertIn("khôi phục 1 file", msg)
        with open(os.path.join(self.dir, "ghi_chu.txt"), encoding="utf-8") as f:
            self.assertIn("Giá: 100", f.read())
        self.assertFalse(os.path.exists(os.path.join(self.dir, "moi.txt")))
        self.assertTrue(os.path.isfile(os.path.join(self.dir, "bang.xlsx")))
        # trạng thái trước khi khôi phục cũng được giữ lại
        others = [d for d in os.listdir(self.bk) if d.startswith("truoc-khi-khoi-phuc")]
        self.assertEqual(len(others), 1)

    def test_code_warnings(self):
        w = filetools.code_warnings("import shutil, os\nshutil.rmtree('x')\nimport requests\n", self.dir)
        self.assertIn("Xoá file hoặc thư mục", w)
        self.assertIn("Kết nối mạng / Internet", w)
        self.assertEqual(filetools.code_warnings("s = 'a'.replace('a', 'b')\nprint(s)", self.dir), [])
        w = filetools.code_warnings("open(r'C:\\Windows\\win.ini')", self.dir)
        self.assertTrue(any("ngoài thư mục" in x for x in w))
        with self.assertRaises(ToolError):
            self.ws.propose_run("print(")

    def test_run_python_reports_output_and_changed_files(self):
        code = ("import openpyxl\n"
                "wb = openpyxl.load_workbook('bang.xlsx')\n"
                "ws = wb.active\n"
                "total = sum(ws.cell(r, 2).value * ws.cell(r, 3).value for r in range(2, ws.max_row + 1))\n"
                "out = openpyxl.Workbook(); out.active.append(['Tổng', total]); out.save('tong.xlsx')\n"
                "open('nhat_ky.txt', 'w').write('xong — tiếng Việt')\n"
                "print('Tổng tiền:', total)\n")
        res = self.ws.apply(self.ws.propose_run(code, "tính tổng"))
        self.assertIn("chạy xong", res)
        self.assertIn("Tổng tiền: 39000", res)
        self.assertIn("file mới: nhat_ky.txt, tong.xlsx", res)
        with open(os.path.join(self.dir, "nhat_ky.txt"), encoding="utf-8") as f:
            self.assertEqual(f.read(), "xong — tiếng Việt")

    def test_run_python_error_and_timeout(self):
        res = self.ws.apply(self.ws.propose_run("raise ValueError('hỏng')"))
        self.assertIn("LỖI", res)
        self.assertIn("ValueError: hỏng", res)
        res = self.ws.apply(self.ws.propose_run("import time\ntime.sleep(30)", timeout=5))
        self.assertIn("QUÁ GIỜ", res)

    def test_run_python_stops_when_user_presses_stop(self):
        ev = threading.Event()
        threading.Timer(0.8, ev.set).start()
        t0 = time.time()
        with self.assertRaises(filetools.Cancelled):
            self.ws.apply(self.ws.propose_run("import time\ntime.sleep(30)"), stop_event=ev)
        self.assertLess(time.time() - t0, 10)


# ------------------------------------------------------------------ vòng lặp của trợ lý (AI giả)
class FakeClient:
    def __init__(self, replies):
        self.replies = list(replies)
        self.prompts = []
        self.usage = {"calls": 0, "in": 0, "out": 0}

    def complete(self, system, user_text, image=None, json_mode=True):
        assert image is None, "chế độ Làm với file không gửi ảnh màn hình"
        self.prompts.append(user_text)
        self.usage["calls"] += 1
        return json.dumps(self.replies.pop(0))


class AgentToolsTests(unittest.TestCase):
    def setUp(self):
        self.dir = make_folder()

    def tearDown(self):
        shutil.rmtree(self.dir, ignore_errors=True)

    def _run(self, replies, decisions):
        import agent as agentmod
        client = FakeClient(replies)
        events = []
        task = tasks.Task(title="Sửa giá", instruction="Đổi giá trong ghi_chu.txt thành 120", mode="tools",
                          workspace=self.dir)
        cfg = Config(min_interval=0, api_key="x")
        with mock.patch.object(agentmod, "make_client", return_value=client):
            ag = agentmod.Agent(cfg, lambda m: None, task=task, region=None,
                                on_event=lambda kind, a, msg, **kw: events.append((kind, msg)))
            decisions = list(decisions)

            def decide():
                while ag.is_alive():
                    if ag.waiting_change is not None and decisions:
                        ag.approve(*decisions.pop(0))
                    time.sleep(0.01)
            ag.start()
            threading.Thread(target=decide, daemon=True).start()
            ag.join(10)
        return ag, client, events

    def test_reads_asks_approval_then_edits(self):
        replies = [
            {"thought": "đọc file", "status": "working", "actions": [{"type": "read_file", "path": "ghi_chu.txt"}]},
            {"thought": "sửa giá", "status": "working",
             "actions": [{"type": "edit_file", "path": "ghi_chu.txt", "old": "Giá: 100", "new": "Giá: 150"}]},
            {"thought": "sửa lại theo góp ý", "status": "working",
             "actions": [{"type": "edit_file", "path": "ghi_chu.txt", "old": "Giá: 100", "new": "Giá: 120"}]},
            {"thought": "xong", "status": "done", "report": "Đã đổi giá thành 120.", "actions": []},
        ]
        ag, client, events = self._run(replies, [(False, "phải là 120"), (True, "")])
        self.assertEqual(ag.outcome[0], "done")
        self.assertIn("Đã đổi giá thành 120.", ag.outcome[1])
        self.assertIn("Đã sửa: ghi_chu.txt", ag.outcome[1])
        self.assertIn("Dòng một", client.prompts[1])                    # kết quả đọc file quay lại cho AI
        self.assertIn('DENIED by the user — nothing was changed. User says: "phải là 120"', client.prompts[2])
        self.assertEqual([k for k, _ in events].count("approval"), 2)
        with open(os.path.join(self.dir, "ghi_chu.txt"), encoding="utf-8") as f:
            self.assertIn("Giá: 120", f.read())
        self.assertTrue(ag.ws.backup_dir and os.path.isdir(ag.ws.backup_dir))
        self.assertIn("bang.xlsx", client.prompts[0])                    # danh sách thư mục gửi kèm lần đầu

    def test_missing_folder_fails_cleanly(self):
        import agent as agentmod
        task = tasks.Task(title="x", mode="tools", workspace=os.path.join(self.dir, "khong_co"))
        with mock.patch.object(agentmod, "make_client", return_value=FakeClient([])):
            ag = agentmod.Agent(Config(min_interval=0, api_key="x"), lambda m: None, task=task)
            ag.start()
            ag.join(5)
        self.assertEqual(ag.outcome[0], "failed")
        self.assertIn("không tìm thấy thư mục", ag.outcome[1])


if __name__ == "__main__":
    unittest.main()
