"""Gọi model AI có thị giác: Gemini (REST) và mọi API tương thích OpenAI
(OpenRouter, Groq, OpenAI...). Chỉ dùng `requests` để đóng gói .exe gọn nhẹ."""
from __future__ import annotations

import base64
import json
import re
import time

import requests


class LLMError(Exception):
    pass


class QuotaError(LLMError):
    """Hết tiền / hết hạn mức: thử lại cũng vô ích nên dừng hẳn."""


class FatalLLMError(QuotaError):
    """Key sai / không có quyền / không có model hoặc đường dẫn (401, 403, 404): làm tiếp chỉ lặp lại lỗi,
    nên việc đang làm dừng hẳn và báo rõ cần sửa gì (trước đây trợ lý cứ thử lại mỗi vài giây tới hết số bước)."""

    def __init__(self, msg: str, status: int = 0):
        super().__init__(msg)
        self.status = status


class RateLimitError(LLMError):
    def __init__(self, msg: str, retry_after: float | None = None, status: int = 429):
        super().__init__(msg)
        self.retry_after = retry_after
        self.status = status

    def friendly(self) -> str:
        if self.status == 429:
            return "Bị giới hạn tốc độ / hết quota (429)"
        return f"Model đang quá tải phía nhà cung cấp ({self.status}), không phải lỗi key"


# ---------------------------------------------------------------- JSON utils
def extract_json(text: str) -> dict:
    """Lấy object JSON đầu tiên trong câu trả lời (bỏ ```json ... ``` nếu có)."""
    if not text:
        raise LLMError("Model trả về rỗng")
    t = text.strip()
    t = re.sub(r"^```(?:json)?\s*", "", t)
    t = re.sub(r"\s*```$", "", t)
    try:
        obj = json.loads(t)
        if isinstance(obj, dict):
            return obj
    except ValueError:
        pass
    start = t.find("{")
    while start != -1:
        depth, in_str, esc = 0, False, False
        for i in range(start, len(t)):
            ch = t[i]
            if in_str:
                if esc:
                    esc = False
                elif ch == "\\":
                    esc = True
                elif ch == '"':
                    in_str = False
            elif ch == '"':
                in_str = True
            elif ch == "{":
                depth += 1
            elif ch == "}":
                depth -= 1
                if depth == 0:
                    try:
                        obj = json.loads(t[start:i + 1])
                        if isinstance(obj, dict):
                            return obj
                    except ValueError:
                        break
                    break
        start = t.find("{", start + 1)
    raise LLMError("Không đọc được JSON từ model: " + text[:300])


def _parse_retry_delay(err_json) -> float | None:
    try:
        for d in err_json["error"].get("details", []):
            delay = d.get("retryDelay")
            if delay:
                return float(str(delay).rstrip("s"))
    except (KeyError, TypeError, ValueError, AttributeError):
        pass
    return None


def _raise_for(resp: requests.Response) -> None:
    if resp.status_code < 400:
        return
    try:
        body = resp.json()
    except ValueError:
        body = None
    detail = ""
    if isinstance(body, dict):
        err = body.get("error")
        detail = err.get("message", "") if isinstance(err, dict) else str(err or "")
    msg = f"HTTP {resp.status_code}: {detail or resp.text[:400]}"
    if resp.status_code in (429, 500, 502, 503, 504, 529):
        ra = resp.headers.get("retry-after")
        retry = float(ra) if ra and ra.replace(".", "", 1).isdigit() else _parse_retry_delay(body)
        raise RateLimitError(msg, retry, resp.status_code)
    low = detail.lower() or resp.text[:400].lower()
    if resp.status_code == 402 or (resp.status_code in (400, 401, 403) and any(
            k in low for k in ("insufficient", "balance", "credit", "额度", "余额", "out of quota"))):
        raise QuotaError(f"Key đã hết hạn mức / hết tiền — {msg}")
    if resp.status_code in (401, 403) or "API key not valid" in detail:
        raise FatalLLMError(f"Key không hợp lệ hoặc không có quyền dùng model này — {msg}", resp.status_code or 401)
    if resp.status_code == 404:
        hint = ("nhà cung cấp (proxy) hiện không phục vụ model này — vào Kết nối AI chọn model khác (bấm Tải danh "
                "sách) rồi Kiểm tra key" if "upstream" in low else "kiểm tra tên model và Base URL ở mục Kết nối AI")
        raise FatalLLMError(f"Không tìm thấy model/đường dẫn ({hint}). {msg}", 404)
    raise LLMError(msg)


# ---------------------------------------------------------------- Clients
class GeminiClient:
    BASE = "https://generativelanguage.googleapis.com/v1beta"

    def __init__(self, api_key: str, model: str, timeout: float = 120, reasoning: str = "default"):
        self.api_key = api_key.strip()
        self.model = model.strip().removeprefix("models/")
        self.timeout = timeout
        # mức suy nghĩ: thấp hơn = trả lời nhanh hơn
        self._levels = list({"low": ["low"], "off": ["minimal", "low"]}.get(reasoning, []))
        self.usage = {"calls": 0, "in": 0, "out": 0}

    def complete(self, system: str, user_text: str, image_jpeg: bytes | None = None,
                 json_mode: bool = True) -> str:
        parts: list[dict] = [{"text": user_text}]
        if image_jpeg:
            parts.append({"inline_data": {"mime_type": "image/jpeg",
                                          "data": base64.b64encode(image_jpeg).decode()}})
        body: dict = {
            "systemInstruction": {"parts": [{"text": system}]},
            "contents": [{"role": "user", "parts": parts}],
        }
        url = f"{self.BASE}/models/{self.model}:generateContent"
        while True:
            gen: dict = {}
            if json_mode:
                gen["responseMimeType"] = "application/json"
            if self._levels:
                gen["thinkingConfig"] = {"thinkingLevel": self._levels[0]}
            body["generationConfig"] = gen
            resp = requests.post(url, json=body, timeout=self.timeout,
                                 headers={"x-goog-api-key": self.api_key})
            # model không hỗ trợ mức suy nghĩ này -> thử mức khác / bỏ hẳn
            if resp.status_code == 400 and self._levels and "think" in resp.text.lower():
                self._levels.pop(0)
                continue
            break
        _raise_for(resp)
        data = resp.json()
        um = data.get("usageMetadata") or {}
        self.usage["calls"] += 1
        self.usage["in"] += int(um.get("promptTokenCount", 0) or 0)
        self.usage["out"] += int(um.get("candidatesTokenCount", 0) or 0) + int(um.get("thoughtsTokenCount", 0) or 0)
        cands = data.get("candidates") or []
        if not cands:
            fb = data.get("promptFeedback", {})
            raise LLMError(f"Gemini không trả lời (bị chặn?): {fb}")
        content_parts = cands[0].get("content", {}).get("parts", []) or []
        text = "".join(p.get("text", "") for p in content_parts if not p.get("thought"))
        if not text:
            raise LLMError(f"Gemini trả về rỗng (finishReason={cands[0].get('finishReason')})")
        return text

    def list_models(self) -> list[str]:
        resp = requests.get(f"{self.BASE}/models", params={"pageSize": 200},
                            headers={"x-goog-api-key": self.api_key}, timeout=30)
        _raise_for(resp)
        out = []
        for m in resp.json().get("models", []):
            if "generateContent" in m.get("supportedGenerationMethods", []):
                name = m.get("name", "").removeprefix("models/")
                if "gemini" in name and not any(x in name for x in ("tts", "image", "embedding")):
                    out.append(name)
        return sorted(out)


class OpenAICompatClient:
    def __init__(self, api_key: str, model: str, base_url: str, timeout: float = 120,
                 reasoning: str = "default"):
        self.api_key = api_key.strip()
        self.model = model.strip()
        self.base_url = base_url.rstrip("/")
        self.timeout = timeout
        # Tham số tuỳ chọn: nếu proxy/model không nhận thì tự bỏ và gửi lại
        self._efforts = list({"low": ["low"], "off": ["none", "minimal", "low"]}.get(reasoning, []))
        self._temperature = True
        self._detail = True
        self.usage = {"calls": 0, "in": 0, "out": 0}

    def _drop_optional(self, err_text: str) -> bool:
        t = err_text.lower()
        if "detail" in t and self._detail:
            self._detail = False
            return True
        if "temperature" in t and self._temperature:
            self._temperature = False
            return True
        if ("reasoning" in t or "effort" in t) and self._efforts:
            self._efforts.pop(0)
            return True
        if any(k in t for k in ("unsupported", "unrecognized", "unknown", "not support",
                                "invalid param", "extra", "not allowed")):
            if self._efforts:
                self._efforts.pop(0)
                return True
            if self._temperature:
                self._temperature = False
                return True
        return False

    def _headers(self) -> dict:
        h = {"Authorization": f"Bearer {self.api_key}"}
        if "openrouter.ai" in self.base_url:
            h["X-Title"] = "Fishyu Hoshi"
        return h

    def complete(self, system: str, user_text: str, image_jpeg: bytes | None = None,
                 json_mode: bool = True) -> str:
        content: list[dict] = [{"type": "text", "text": user_text}]
        if image_jpeg:
            b64 = base64.b64encode(image_jpeg).decode()
            image_url = {"url": f"data:image/jpeg;base64,{b64}"}
            if self._detail:
                image_url["detail"] = "high"   # ảnh chi tiết cao: nút nhỏ, chữ nhỏ rõ hơn → bấm trúng hơn
            content.append({"type": "image_url", "image_url": image_url})
        while True:
            for part in content:            # proxy không nhận "detail" thì gửi lại không có nó
                if part.get("type") == "image_url" and not self._detail:
                    part["image_url"].pop("detail", None)
            body: dict = {
                "model": self.model,
                "messages": [{"role": "system", "content": system},
                             {"role": "user", "content": content}],
            }
            if self._temperature:
                body["temperature"] = 0.2
            if self._efforts:
                body["reasoning_effort"] = self._efforts[0]
            resp = requests.post(f"{self.base_url}/chat/completions", json=body,
                                 headers=self._headers(), timeout=self.timeout)
            if resp.status_code == 400 and self._drop_optional(resp.text):
                continue
            break
        _raise_for(resp)
        data = resp.json()
        if "error" in data:
            raise LLMError(str(data["error"])[:400])
        u = data.get("usage") or {}
        self.usage["calls"] += 1
        self.usage["in"] += int(u.get("prompt_tokens", 0) or 0)
        self.usage["out"] += int(u.get("completion_tokens", 0) or 0)
        try:
            msg = data["choices"][0]["message"]["content"]
        except (KeyError, IndexError, TypeError):
            raise LLMError(f"Phản hồi lạ: {str(data)[:300]}")
        if isinstance(msg, list):
            msg = "".join(p.get("text", "") for p in msg if isinstance(p, dict))
        return msg or ""

    def list_models(self) -> list[str]:
        resp = requests.get(f"{self.base_url}/models", headers=self._headers(), timeout=30)
        _raise_for(resp)
        ids = [m.get("id", "") for m in resp.json().get("data", []) if m.get("id")]
        # model "chính chủ" (không có tiền tố người bán/xxx/) lên đầu danh sách
        return sorted(ids, key=lambda s: ("/" in s, s.lower()))


def make_client(cfg):
    if cfg.provider == "gemini":
        return GeminiClient(cfg.api_key, cfg.model, reasoning=cfg.reasoning)
    return OpenAICompatClient(cfg.api_key, cfg.model, cfg.base_url, reasoning=cfg.reasoning)


def complete_with_retry(client, system, user_text, image, stop_event, log,
                        max_retries: int = 6) -> str:
    """Gọi model, tự chờ và thử lại khi dính giới hạn tốc độ (429) hoặc lỗi mạng."""
    delay = 5.0
    for attempt in range(max_retries + 1):
        try:
            return client.complete(system, user_text, image)
        except RateLimitError as e:
            wait = e.retry_after or delay
            log(f"⏳ {e.friendly()}, chờ {wait:.0f}s rồi thử lại...")
        except FatalLLMError as e:
            # 404 đôi khi chỉ là trục trặc tạm của proxy: thử thêm 2 lần, vẫn lỗi thì dừng hẳn
            if e.status != 404 or attempt >= 2 or attempt == max_retries:
                raise
            wait = 4.0 * (attempt + 1)
            log(f"⚠ {str(e)[:160]} — thử lại sau {wait:.0f}s ({attempt + 1}/2)")
        except requests.RequestException as e:
            wait = delay
            log(f"⚠ Lỗi mạng ({e.__class__.__name__}), thử lại sau {wait:.0f}s")
        if attempt == max_retries:
            break
        end = time.time() + wait
        while time.time() < end:
            if stop_event.is_set():
                raise LLMError("Đã dừng")
            time.sleep(0.2)
        delay = min(delay * 2, 90)
    raise LLMError("Thử lại quá nhiều lần, API vẫn lỗi / hết quota")


def check_quota(cfg) -> str:
    """Thử đọc hạn mức của key qua API kiểu OpenAI (/dashboard/billing/...).
    Nhiều proxy bán key (one-api / new-api) hỗ trợ; nhà cung cấp khác thì không."""
    import datetime as dt

    if cfg.provider == "gemini":
        return ("Gemini không có API xem hạn mức. Xem trong Google AI Studio: "
                "aistudio.google.com → Usage / Rate limit.")
    c = OpenAICompatClient(cfg.api_key, cfg.model, cfg.base_url)
    h = c._headers()
    try:
        r = requests.get(f"{c.base_url}/dashboard/billing/subscription", headers=h, timeout=30)
    except requests.RequestException as e:
        return f"Lỗi mạng: {e}"
    if r.status_code in (401, 403):
        _raise_for(r)
    try:
        sub = r.json()
    except ValueError:
        sub = None
    if r.status_code >= 400 or not isinstance(sub, dict) or "hard_limit_usd" not in sub:
        return ("Nhà cung cấp này không cho xem hạn mức qua API. Cách duy nhất là xem trong trang "
                "quản lý tài khoản của người tạo key (với CKEY: đăng nhập ckey.vn → AI API Console).")
    limit = float(sub.get("hard_limit_usd") or 0)
    today = dt.date.today()
    used = None
    try:
        r2 = requests.get(f"{c.base_url}/dashboard/billing/usage", headers=h, timeout=30,
                          params={"start_date": (today - dt.timedelta(days=99)).isoformat(),
                                  "end_date": (today + dt.timedelta(days=1)).isoformat()})
        if r2.status_code < 400:
            used = float(r2.json().get("total_usage", 0) or 0) / 100  # đơn vị cent -> USD
    except (requests.RequestException, ValueError, AttributeError):
        pass
    lines = []
    if limit >= 1e6:
        lines.append("Hạn mức key: không giới hạn riêng (dùng chung số dư tài khoản của chủ key).")
    else:
        lines.append(f"Hạn mức key: ${limit:,.2f}")
    if used is not None:
        lines.append(f"Đã dùng (≈100 ngày gần đây): ${used:,.4f}")
        if limit < 1e6:
            lines.append(f"Còn lại ước tính: ${max(0.0, limit - used):,.4f}")
    exp = sub.get("access_until")
    if exp:
        try:
            lines.append("Hết hạn: " + dt.datetime.fromtimestamp(int(exp)).strftime("%d/%m/%Y"))
        except (ValueError, OSError, OverflowError):
            pass
    lines.append("(Số liệu do nhà cung cấp tự báo, có thể là đơn vị quy đổi riêng của họ.)")
    return "\n".join(lines)
