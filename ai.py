"""Lớp gọi AI (Groq / Claude) + nhận giọng nói (Groq Whisper) + so khớp câu đọc. Không phụ thuộc Streamlit."""
import difflib
import re

import requests

GROQ_CHAT = "https://api.groq.com/openai/v1/chat/completions"
GROQ_STT = "https://api.groq.com/openai/v1/audio/transcriptions"
ANTHROPIC = "https://api.anthropic.com/v1/messages"
DEFAULT_MODELS = {"groq": "llama-3.3-70b-versatile", "claude": "claude-sonnet-5-5"}
STT_MODEL = "whisper-large-v3-turbo"


class AIError(RuntimeError):
    pass


def _check(r, who):
    if r.status_code >= 400:
        raise AIError(f"{who} trả về lỗi {r.status_code}: {r.text[:300]}")
    return r.json()


def chat(provider, model, api_key, messages, system="", max_tokens=900, timeout=60):
    provider = (provider or "groq").lower()
    if provider not in DEFAULT_MODELS:
        raise AIError(f"Nhà cung cấp AI không hợp lệ: {provider} (chỉ hỗ trợ groq hoặc claude)")
    if not api_key:
        raise AIError("Chưa có API key cho " + provider + " trong Secrets")
    model = model or DEFAULT_MODELS[provider]
    try:
        if provider == "groq":
            msgs = ([{"role": "system", "content": system}] if system else []) + messages
            r = requests.post(GROQ_CHAT, timeout=timeout, headers={"Authorization": "Bearer " + api_key},
                              json={"model": model, "messages": msgs, "max_tokens": max_tokens, "temperature": 0.4})
            return _check(r, "Groq")["choices"][0]["message"]["content"].strip()
        body = {"model": model, "max_tokens": max_tokens, "messages": messages}
        if system:
            body["system"] = system
        r = requests.post(ANTHROPIC, timeout=timeout, json=body,
                          headers={"x-api-key": api_key, "anthropic-version": "2023-06-01"})
        data = _check(r, "Claude")
        return "".join(b.get("text", "") for b in data["content"] if b.get("type") == "text").strip()
    except requests.RequestException as e:
        raise AIError(f"Không kết nối được {provider}: {e}")


def transcribe(api_key, audio_bytes, filename="speech.wav", model=STT_MODEL, language="en", timeout=60):
    if not api_key:
        raise AIError("Chưa có GROQ_API_KEY trong Secrets (cần cho nhận giọng nói)")
    try:
        r = requests.post(GROQ_STT, timeout=timeout, headers={"Authorization": "Bearer " + api_key},
                          files={"file": (filename, audio_bytes)},
                          data={"model": model, "language": language, "response_format": "json", "temperature": 0})
        return _check(r, "Groq Whisper").get("text", "").strip()
    except requests.RequestException as e:
        raise AIError(f"Không kết nối được Groq: {e}")


# ---------- So khớp câu đọc với câu gốc ----------
def _norm(w):
    return "".join(re.findall(r"[a-z0-9]+", w.lower()))   # bỏ dấu nháy/dấu câu: "It's" = "its"


def compare_words(target, heard):
    """Trả về (điểm %, markdown câu gốc với từ sót/sai tô đỏ, danh sách từ sót/sai)."""
    tt = [(w, _norm(w)) for w in target.split()]
    tt = [x for x in tt if x[1]]
    hh = [n for n in (_norm(w) for w in heard.split()) if n]
    ok = [False] * len(tt)
    for a, _, size in difflib.SequenceMatcher(None, [n for _, n in tt], hh, autojunk=False).get_matching_blocks():
        for k in range(a, a + size):
            ok[k] = True
    clean = lambda w: w.replace("[", "").replace("]", "")
    md = " ".join(clean(w) if g else f":red[{clean(w)}]" for (w, _), g in zip(tt, ok))
    return round(100 * sum(ok) / max(1, len(tt))), md, [w for (w, _), g in zip(tt, ok) if not g]


# ---------- Nội dung nhắc (prompt) ----------
def clip_transcript(lines, max_chars=9000):
    text = "\n".join(l["text"] for l in lines)
    return text if len(text) <= max_chars else text[:max_chars] + "\n[...phụ đề còn dài, đã cắt bớt]"


TUTOR = ("Bạn là trợ lý AI dạy tiếng Anh cho người Việt (trình độ trung cấp). "
         "Cách xưng hô: gọi người học là “bạn” và tự xưng là “AI”; tuyệt đối không dùng “em”, “cô”, “bác”, “thầy”, “mình”. "
         "Luôn giải thích bằng tiếng Việt, giữ nguyên ví dụ và từ khóa bằng tiếng Anh. Ngắn gọn, rõ ràng, dùng gạch đầu dòng khi liệt kê. "
         "Khi nói về nội dung video chỉ dựa vào phụ đề được cung cấp; nếu phụ đề không nhắc tới thì nói thẳng là video không đề cập.")


def system_with_transcript(title, transcript):
    return f"{TUTOR}\n\nTiêu đề video: {title}\nPHỤ ĐỀ VIDEO:\n{transcript}"


SUMMARY_PROMPT = ("Tóm tắt video này cho người học tiếng Anh:\n"
                  "1) Tóm tắt 4-5 câu bằng tiếng Việt.\n"
                  "2) 6-8 từ/cụm từ đáng học (tiếng Anh – nghĩa tiếng Việt – câu ví dụ lấy từ video).\n"
                  "3) 1 điểm ngữ pháp hoặc cách diễn đạt đáng chú ý, giải thích ngắn.")

QUIZ_PROMPT = ("Hãy đặt MỘT câu hỏi hiểu bài bằng tiếng Anh về nội dung video, mức dễ đến trung bình, "
               "khác với các câu đã hỏi: {prev}. Chỉ trả về đúng câu hỏi, không kèm đáp án hay giải thích.")

QUIZ_FEEDBACK = ("Câu hỏi: {q}\nCâu trả lời của bạn học: {a}\n\nHãy nhận xét bằng tiếng Việt, mở đầu đúng câu: “Chào bạn, AI nhận xét câu trả lời của bạn như sau:” rồi lần lượt:\n"
                 "1) Đúng / một phần / chưa đúng so với nội dung video (nêu ngắn gọn lý do).\n"
                 "2) Lỗi ngữ pháp hoặc từ vựng trong câu trả lời (nếu có) và cách sửa.\n"
                 "3) Một câu trả lời mẫu tự nhiên hơn bằng tiếng Anh.\n4) Một lời động viên ngắn.")

SPEAK_FEEDBACK = ("Bạn học đang tập đọc to một câu.\nCâu gốc: {t}\nMáy nhận giọng nghe được: {h}\nCác từ bị sót hoặc nghe khác: {m}\n\n"
                  "Nhận xét ngắn bằng tiếng Việt, mở đầu đúng câu: “Chào bạn, AI nhận xét phần đọc của bạn như sau:” rồi (1) khen điểm tốt, (2) với mỗi từ sai, chỉ cách phát âm (có thể dùng IPA hoặc "
                  "so sánh với âm tiếng Việt), (3) mẹo nối âm/nhấn nhịp cho cả câu. Lưu ý bản nghe được là do máy tự nhận nên "
                  "có thể sai sót, đừng kết luận chắc chắn.")

