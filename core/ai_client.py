"""Client gọi AI qua API + vòng lặp TOOL-CALLING (AI gọi công cụ -> chạy -> trả kết quả -> lặp).

Bốn nhà: claude (Anthropic Messages API), gpt (OpenAI), deepseek (OpenAI-compatible),
antigravity = Gemini (generativelanguage.googleapis.com). Giữ MỘT lịch sử TRUNG LẬP
(user/assistant/tool), chuyển sang định dạng từng nhà khi gọi. API key lưu data/ai_connect.json
(data/ trong .gitignore); KHÔNG log key, KHÔNG log nội dung request.

THUẦN core: ``requests`` nạp trong hàm (thuốc chạy offline không cần mạng).
"""

from __future__ import annotations

import json
import os
from dataclasses import dataclass, field
from typing import Any, Callable, Optional

TOOL_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

#: Nhà cung cấp -> nhãn tab, model mặc định, kiểu API, base URL (OpenAI-compatible).
#: Model mặc định CÓ THỂ cần cập nhật theo thời gian — người dùng sửa được ở ô "Model".
NHA: dict[str, dict] = {
    "claude": {"ten": "Claude (Anthropic)", "model": "claude-sonnet-5-5", "kieu": "anthropic",
               "key_url": "https://console.anthropic.com/settings/keys"},
    "gpt": {"ten": "GPT (OpenAI)", "model": "gpt-5.1", "kieu": "openai",
            "base": "https://api.openai.com/v1", "key_url": "https://platform.openai.com/api-keys"},
    "antigravity": {"ten": "Antigravity (Gemini)", "model": "gemini-3.8-flash", "kieu": "gemini",
                    "key_url": "https://aistudio.google.com/apikey"},
    "deepseek": {"ten": "DeepSeek", "model": "deepseek-chat", "kieu": "openai",
                 "base": "https://api.deepseek.com/v1",
                 "key_url": "https://platform.deepseek.com/api_keys"},
}
ANTHROPIC_OAUTH_BETA = "oauth-2025-04-20"
#: Thứ tự hiện tab con (theo yêu cầu người dùng).
THU_TU = ("claude", "gpt", "antigravity", "deepseek")

HET_GIO = 180  # giây — model tool-use có thể chậm


@dataclass
class CauHinh:
    provider: str
    api_key: str = ""
    model: str = ""
    base_url: str = ""
    kieu: str = ""
    he_thong: str = ""
    #: Token OAuth (đăng nhập tài khoản Claude kiểu Claude Code) — nếu có thì dùng thay api_key.
    oauth_token: str = ""

    def hop_le(self) -> bool:
        co_xac_thuc = (self.api_key or "").strip() or (self.oauth_token or "").strip()
        return bool(co_xac_thuc and (self.model or "").strip())


# --------------------------------------------------------------------------- cấu hình (đĩa)
def _duong_cfg() -> str:
    return os.path.join(TOOL_DIR, "data", "ai_connect.json")


def nap_cau_hinh() -> dict:
    """{provider: {api_key, model}} — thiếu thì điền mặc định từ NHA."""
    data: dict = {}
    try:
        with open(_duong_cfg(), "r", encoding="utf-8") as f:
            data = json.load(f) or {}
    except Exception:  # noqa: BLE001
        data = {}
    ra: dict = {}
    for pv in THU_TU:
        cu = data.get(pv) or {}
        ra[pv] = {
            "api_key": str(cu.get("api_key", "")),
            "model": str(cu.get("model") or NHA[pv]["model"]),
            "oauth": cu.get("oauth") or {},
        }
    return ra


def _ghi(data: dict) -> None:
    os.makedirs(os.path.dirname(_duong_cfg()), exist_ok=True)
    with open(_duong_cfg(), "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)


def luu_cau_hinh(provider: str, api_key: str, model: str) -> None:
    data = nap_cau_hinh()
    cu = data.get(provider, {})
    data[provider] = {"api_key": api_key or "", "model": model or NHA[provider]["model"],
                      "oauth": cu.get("oauth") or {}}
    _ghi(data)


def luu_oauth(provider: str, oauth: dict) -> None:
    data = nap_cau_hinh()
    d = data.get(provider, {})
    d["oauth"] = oauth or {}
    data[provider] = d
    _ghi(data)


def xoa_oauth(provider: str) -> None:
    luu_oauth(provider, {})


def co_oauth(provider: str) -> bool:
    return bool((nap_cau_hinh().get(provider, {}).get("oauth") or {}).get("access_token"))


def access_token_moi(provider: str) -> str:
    """Token OAuth còn hạn (tự làm mới bằng refresh_token nếu sắp hết). "" nếu chưa liên kết."""
    from core import claude_oauth
    oauth = nap_cau_hinh().get(provider, {}).get("oauth") or {}
    if not oauth.get("access_token"):
        return ""
    if claude_oauth.token_con_han(oauth):
        return oauth["access_token"]
    if oauth.get("refresh_token"):
        try:
            moi = claude_oauth.lam_moi(oauth["refresh_token"])
        except Exception:  # noqa: BLE001
            return ""
        luu_oauth(provider, moi)
        return moi.get("access_token", "")
    return ""


def cau_hinh_cua(provider: str, he_thong: str = "") -> CauHinh:
    meta = NHA[provider]
    cfg = nap_cau_hinh()[provider]
    return CauHinh(provider=provider, api_key=cfg["api_key"], model=cfg["model"],
                   base_url=meta.get("base", ""), kieu=meta["kieu"], he_thong=he_thong)


# --------------------------------------------------------------------------- chuyển lịch sử
def _sang_anthropic(msgs: list[dict]) -> list[dict]:
    out: list[dict] = []
    for m in msgs:
        role = m["role"]
        if role == "user":
            out.append({"role": "user", "content": [{"type": "text", "text": m.get("text", "")}]})
        elif role == "assistant":
            content: list[dict] = []
            if m.get("text"):
                content.append({"type": "text", "text": m["text"]})
            for tc in m.get("tool_calls", []) or []:
                content.append({"type": "tool_use", "id": tc["id"], "name": tc["name"],
                                "input": tc.get("args") or {}})
            out.append({"role": "assistant", "content": content or [{"type": "text", "text": ""}]})
        elif role == "tool":
            block = {"type": "tool_result", "tool_use_id": m.get("tool_call_id"),
                     "content": m.get("text", "")}
            if (out and out[-1]["role"] == "user" and isinstance(out[-1]["content"], list)
                    and out[-1]["content"] and out[-1]["content"][0].get("type") == "tool_result"):
                out[-1]["content"].append(block)
            else:
                out.append({"role": "user", "content": [block]})
    return out


def _sang_openai(he_thong: str, msgs: list[dict]) -> list[dict]:
    out: list[dict] = []
    if he_thong:
        out.append({"role": "system", "content": he_thong})
    for m in msgs:
        role = m["role"]
        if role == "user":
            out.append({"role": "user", "content": m.get("text", "")})
        elif role == "assistant":
            o: dict = {"role": "assistant", "content": m.get("text") or None}
            if m.get("tool_calls"):
                o["tool_calls"] = [{"id": tc["id"], "type": "function",
                                    "function": {"name": tc["name"],
                                                 "arguments": json.dumps(tc.get("args") or {},
                                                                         ensure_ascii=False)}}
                                   for tc in m["tool_calls"]]
            out.append(o)
        elif role == "tool":
            out.append({"role": "tool", "tool_call_id": m.get("tool_call_id"),
                        "content": m.get("text", "")})
    return out


def _sang_gemini(msgs: list[dict]) -> list[dict]:
    out: list[dict] = []
    for m in msgs:
        role = m["role"]
        if role == "user":
            out.append({"role": "user", "parts": [{"text": m.get("text", "")}]})
        elif role == "assistant":
            parts: list[dict] = []
            if m.get("text"):
                parts.append({"text": m["text"]})
            for tc in m.get("tool_calls", []) or []:
                part = {"functionCall": {"name": tc["name"], "args": tc.get("args") or {}}}
                # Gemini 3 BẮT giữ thoughtSignature trên functionCall khi gửi lại -> thiếu = HTTP 400.
                if tc.get("sig"):
                    part["thoughtSignature"] = tc["sig"]
                parts.append(part)
            out.append({"role": "model", "parts": parts or [{"text": ""}]})
        elif role == "tool":
            block = {"functionResponse": {"name": m.get("name"),
                                          "response": {"result": m.get("text", "")}}}
            if (out and out[-1]["role"] == "user" and out[-1]["parts"]
                    and "functionResponse" in out[-1]["parts"][0]):
                out[-1]["parts"].append(block)
            else:
                out.append({"role": "user", "parts": [block]})
    return out


_KIEU_GEMINI = {"string": "STRING", "integer": "INTEGER", "number": "NUMBER",
                "boolean": "BOOLEAN", "object": "OBJECT", "array": "ARRAY"}


def _schema_gemini(s: Any) -> Any:
    """JSON Schema -> schema Gemini chấp nhận (type HOA, bỏ khoá lạ)."""
    if not isinstance(s, dict):
        return s
    ra: dict = {}
    if "type" in s:
        ra["type"] = _KIEU_GEMINI.get(str(s["type"]).lower(), "STRING")
    for k in ("description", "enum"):
        if k in s:
            ra[k] = s[k]
    if "properties" in s and isinstance(s["properties"], dict):
        ra["properties"] = {k: _schema_gemini(v) for k, v in s["properties"].items()}
    if "required" in s:
        ra["required"] = s["required"]
    if "items" in s:
        ra["items"] = _schema_gemini(s["items"])
    return ra


# --------------------------------------------------------------------------- gọi từng nhà
def _kiem(r) -> None:
    if not getattr(r, "ok", False):
        body = ""
        try:
            body = (r.text or "")[:400]
        except Exception:  # noqa: BLE001
            pass
        raise RuntimeError(f"HTTP {getattr(r, 'status_code', '?')}: {body}")


def _anthropic(cfg: CauHinh, msgs: list[dict], tools: list[dict]) -> dict:
    import requests
    payload: dict = {"model": cfg.model, "max_tokens": 4096, "messages": _sang_anthropic(msgs)}
    headers = {"anthropic-version": "2023-06-01", "content-type": "application/json"}
    if cfg.oauth_token:
        # Token OAuth (Claude Code): dùng Bearer + beta, KHÔNG gửi x-api-key. Credential này
        # đòi hệ thống bắt đầu bằng danh tính Claude Code -> chèn làm khối system đầu.
        headers["authorization"] = f"Bearer {cfg.oauth_token}"
        headers["anthropic-beta"] = ANTHROPIC_OAUTH_BETA
        sys_blocks = [{"type": "text", "text": "You are Claude Code, Anthropic's official CLI for Claude."}]
        if cfg.he_thong:
            sys_blocks.append({"type": "text", "text": cfg.he_thong})
        payload["system"] = sys_blocks
    else:
        headers["x-api-key"] = cfg.api_key
        if cfg.he_thong:
            payload["system"] = cfg.he_thong
    if tools:
        payload["tools"] = [{"name": t["name"], "description": t["description"],
                             "input_schema": t["input_schema"]} for t in tools]
    r = requests.post("https://api.anthropic.com/v1/messages", json=payload,
                      headers=headers, timeout=HET_GIO)
    _kiem(r)
    data = r.json()
    text, calls = "", []
    for b in data.get("content", []) or []:
        if b.get("type") == "text":
            text += b.get("text", "")
        elif b.get("type") == "tool_use":
            calls.append({"id": b.get("id"), "name": b.get("name"), "args": b.get("input") or {}})
    return {"text": text, "tool_calls": calls}


def _openai(cfg: CauHinh, msgs: list[dict], tools: list[dict]) -> dict:
    import requests
    payload: dict = {"model": cfg.model, "messages": _sang_openai(cfg.he_thong, msgs)}
    if tools:
        payload["tools"] = [{"type": "function",
                             "function": {"name": t["name"], "description": t["description"],
                                          "parameters": t["input_schema"]}} for t in tools]
        payload["tool_choice"] = "auto"
    base = (cfg.base_url or "https://api.openai.com/v1").rstrip("/")
    r = requests.post(base + "/chat/completions", json=payload,
                      headers={"Authorization": f"Bearer {cfg.api_key}",
                               "Content-Type": "application/json"}, timeout=HET_GIO)
    _kiem(r)
    msg = (r.json().get("choices") or [{}])[0].get("message", {}) or {}
    calls = []
    for tc in msg.get("tool_calls") or []:
        fn = tc.get("function", {}) or {}
        try:
            a = json.loads(fn.get("arguments") or "{}")
        except Exception:  # noqa: BLE001
            a = {}
        calls.append({"id": tc.get("id"), "name": fn.get("name"), "args": a})
    return {"text": msg.get("content") or "", "tool_calls": calls}


def _gemini(cfg: CauHinh, msgs: list[dict], tools: list[dict]) -> dict:
    import requests
    payload: dict = {"contents": _sang_gemini(msgs)}
    if cfg.he_thong:
        payload["system_instruction"] = {"parts": [{"text": cfg.he_thong}]}
    if tools:
        payload["tools"] = [{"function_declarations": [
            {"name": t["name"], "description": t["description"],
             "parameters": _schema_gemini(t["input_schema"])} for t in tools]}]
    url = (f"https://generativelanguage.googleapis.com/v1beta/models/"
           f"{cfg.model}:generateContent?key={cfg.api_key}")
    r = requests.post(url, json=payload, headers={"Content-Type": "application/json"},
                      timeout=HET_GIO)
    _kiem(r)
    cand = (r.json().get("candidates") or [{}])[0]
    parts = ((cand.get("content") or {}).get("parts") or [])
    text, calls = "", []
    for i, p in enumerate(parts):
        if "text" in p:
            text += p["text"]
        elif "functionCall" in p:
            fc = p["functionCall"]
            calls.append({"id": f"{fc.get('name')}_{i}", "name": fc.get("name"),
                          "args": fc.get("args") or {}, "sig": p.get("thoughtSignature")})
    return {"text": text, "tool_calls": calls}


_HAM = {"anthropic": _anthropic, "openai": _openai, "gemini": _gemini}


def _tom_tat_tu_cong_cu(msgs: list[dict]) -> str:
    """Dựng câu trả lời DỰ PHÒNG từ kết quả công cụ gần nhất — để không bao giờ im lặng."""
    phan = [m.get("text", "") for m in msgs if m.get("role") == "tool" and m.get("text")]
    if not phan:
        return ""
    return "Đã chạy xong công cụ. Kết quả:\n" + "\n".join(phan[-5:])


# --------------------------------------------------------------------------- vòng lặp
def tra_loi(cfg: CauHinh, lich_su: list[dict], tools: list[dict],
            chay_cong_cu: Callable[[str, dict], str],
            on_su_kien: Optional[Callable[[str, str], None]] = None,
            max_vong: int = 8, goi: Optional[Callable] = None) -> tuple[str, list[dict]]:
    """Chạy một lượt hội thoại, tự gọi công cụ tới khi AI trả lời xong.

    ``lich_su`` = tin nhắn TRUNG LẬP (gồm tin người dùng mới nhất). Trả (văn bản cuối, lịch sử
    mới). ``on_su_kien(loai, noi_dung)`` với loai ∈ assistant|tool_call|tool_result (để vẽ UI).
    ``goi`` chỉ cho thuốc tiêm giả lập; mặc định chọn theo cfg.kieu.
    """
    ham = goi or _HAM.get(cfg.kieu)
    if ham is None:
        raise ValueError(f"Chưa hỗ trợ kiểu API: {cfg.kieu}")
    msgs = list(lich_su)
    cuoi = ""
    da_chay_cc = False  # đã gọi công cụ nào chưa (để ép tóm tắt nếu text cuối rỗng)
    for _ in range(max(1, max_vong)):
        turn = ham(cfg, msgs, tools)
        txt = turn.get("text") or ""
        calls = turn.get("tool_calls") or []
        if txt and on_su_kien:
            on_su_kien("assistant", txt)
        if not calls:
            # DeepSeek & vài model hay trả text RỖNG sau khi gọi công cụ -> "chạy mô-đun rồi im lặng".
            # Ép một lượt BỎ công cụ để model buộc tóm tắt; vẫn rỗng thì dựng tóm tắt từ kết quả.
            if not txt and da_chay_cc:
                try:
                    txt = (ham(cfg, msgs, []).get("text") or "").strip()
                except Exception:  # noqa: BLE001
                    txt = ""
                if not txt:
                    txt = _tom_tat_tu_cong_cu(msgs)
                if txt and on_su_kien:
                    on_su_kien("assistant", txt)
            msgs.append({"role": "assistant", "text": txt})
            return txt, msgs
        da_chay_cc = True
        cuoi = txt
        msgs.append({"role": "assistant", "text": txt, "tool_calls": calls})
        for tc in calls:
            if on_su_kien:
                try:
                    mo_ta = f"{tc['name']}({json.dumps(tc.get('args') or {}, ensure_ascii=False)})"
                except Exception:  # noqa: BLE001
                    mo_ta = tc.get("name", "?")
                on_su_kien("tool_call", mo_ta)
            try:
                kq = chay_cong_cu(tc["name"], tc.get("args") or {})
            except Exception as e:  # noqa: BLE001
                kq = f"LỖI: {e}"
            if on_su_kien:
                on_su_kien("tool_result", str(kq))
            msgs.append({"role": "tool", "tool_call_id": tc.get("id"), "name": tc.get("name"),
                         "text": str(kq)})
    if not cuoi and da_chay_cc:
        cuoi = _tom_tat_tu_cong_cu(msgs)
    msgs.append({"role": "assistant", "text": cuoi})
    return (cuoi or "(Đã đạt số vòng tối đa — dừng.)"), msgs
