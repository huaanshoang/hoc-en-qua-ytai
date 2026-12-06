import hashlib
import json
import random
import xml.etree.ElementTree as ET
from pathlib import Path

import requests
import streamlit as st

import ai
from captions import fetch_captions
from player import build_html
from vocab import build_vocab_html

POSTER = "https://i.ytimg.com/vi_webp/SyJlbqiZABQ/hq720.webp"
HAS_IFRAME = hasattr(st, "iframe")      # st.iframe có từ Streamlit 1.56; bản cũ dùng components.html


def render_html(html: str, height):
    """Nhúng HTML vào iframe. Bản mới: st.iframe (height="content" = tự co theo nội dung). Bản cũ: components.html."""
    if HAS_IFRAME:
        st.iframe(html, height=height)
    else:
        import streamlit.components.v1 as components
        components.html(html, height=height if isinstance(height, int) else 780)
HERE = Path(__file__).parent

st.set_page_config(page_title="Learn En through YT & AI", page_icon="🎧", layout="centered",
                   initial_sidebar_state="expanded")
st.markdown("<style>.block-container{padding-top:1.2rem;padding-bottom:2rem}h1{font-size:1.5rem!important}</style>",
            unsafe_allow_html=True)
st.title("📚 Học tiếng Anh qua Youtube & AI")


def secret(name: str) -> str:
    try:
        return str(st.secrets.get(name, "") or "")
    except Exception:          # chưa có file secrets
        return ""


@st.cache_data
def load_channels():
    return json.loads((HERE / "kenh_yt.json").read_text(encoding="utf-8"))


@st.cache_data(ttl=600, show_spinner=False)
def latest_videos(channel_id: str, api_key: str):
    """5 video mới nhất: RSS của YouTube, dự phòng YouTube Data API nếu có khóa."""
    errs = []
    try:
        r = requests.get("https://www.youtube.com/feeds/videos.xml", params={"channel_id": channel_id},
                         headers={"User-Agent": "Mozilla/5.0"}, timeout=15)
        r.raise_for_status()
        ns = {"a": "http://www.w3.org/2005/Atom", "yt": "http://www.youtube.com/xml/schemas/2015"}
        vids = [{"id": e.find("yt:videoId", ns).text, "title": e.find("a:title", ns).text}
                for e in ET.fromstring(r.content).findall("a:entry", ns)[:5]]
        if vids:
            return vids
        errs.append("RSS: không có video")
    except Exception as e:
        errs.append(f"RSS: {e}")
    if api_key:
        try:
            r = requests.get("https://www.googleapis.com/youtube/v3/playlistItems", timeout=15, params={
                "part": "snippet", "maxResults": 5, "playlistId": "UU" + channel_id[2:], "key": api_key})
            r.raise_for_status()
            return [{"id": i["snippet"]["resourceId"]["videoId"], "title": i["snippet"]["title"]}
                    for i in r.json()["items"]]
        except Exception as e:
            errs.append(f"API: {e}")
    raise RuntimeError(" | ".join(errs))


@st.cache_data(ttl=3600, show_spinner=False)
def get_captions(video_id: str, proxy_url: str, cookies: str):
    return fetch_captions(video_id, proxy_url, cookies)


# --- AI -----------------------------------------------------------------------
QUALITY_TASKS = {"quiz", "speak"}      # việc cần chất lượng: có thể dùng nhà cung cấp/model riêng
LABELS = {"groq": "Groq", "claude": "Claude"}


def ai_settings(task: str):
    prov, model = (secret("AI_PROVIDER") or "groq").lower(), secret("AI_MODEL")
    if task in QUALITY_TASKS and secret("AI_QUALITY_PROVIDER"):
        prov, model = secret("AI_QUALITY_PROVIDER").lower(), secret("AI_QUALITY_MODEL")
    key = secret("ANTHROPIC_API_KEY" if prov == "claude" else "GROQ_API_KEY")
    return prov, model or ai.DEFAULT_MODELS.get(prov, ""), key


def ai_limit() -> int:
    try:
        return int(secret("AI_MAX_CALLS") or 40)
    except ValueError:
        return 40


def spend_call():
    used, limit = st.session_state.get("ai_calls", 0), ai_limit()
    if used >= limit:
        raise ai.AIError(f"Đã dùng hết {limit} lượt AI trong phiên này. Tải lại trang để đặt lại.")
    st.session_state["ai_calls"] = used + 1


def run_ai(task, messages, system, max_tokens=900):
    """Gọi AI; lỗi thì hiện thông báo và trả về None."""
    try:
        spend_call()
        prov, model, key = ai_settings(task)
        return ai.chat(prov, model, key, messages, system, max_tokens)
    except Exception as e:
        st.error(f"Lỗi AI: {e}")
        return None


def ai_gate() -> bool:
    pw = secret("APP_PASSWORD")
    if not pw or st.session_state.get("authed"):
        return True
    p = st.text_input("Mật khẩu để dùng AI", type="password", key="pw_in")
    if p and p == pw:
        st.session_state["authed"] = True
        st.rerun(scope="fragment")
    elif p:
        st.error("Sai mật khẩu")
    return False


def fmt(s: float) -> str:
    return f"{int(s // 60)}:{int(s % 60):02d}"


@st.fragment
def ai_panel(video_id: str, title: str, lines: list):
    """Các nút học với AI. Chạy trong fragment nên bấm nút không làm khung video tải lại."""
    if not lines:
        st.info("Video này chưa có phụ đề nên chưa dùng được các nút AI.")
        return
    if not ai_gate():
        return
    S = st.session_state.setdefault(f"ai_{video_id}", {})
    system = ai.system_with_transcript(title, ai.clip_transcript(lines))
    mode = st.segmented_control("Chế độ học", ["Tóm tắt", "Tập nói", "Hỏi AI", "AI hỏi"],
                                key=f"mode_{video_id}", label_visibility="collapsed")
    prov, model, _ = ai_settings("chat")
    st.caption(f"{LABELS.get(prov, prov)} · {model} · còn {ai_limit() - st.session_state.get('ai_calls', 0)} lượt")

    if mode == "Tóm tắt":
        if st.button("Tạo tóm tắt", key=f"sum_{video_id}"):
            with st.spinner("AI đang đọc phụ đề…"):
                r = run_ai("summary", [{"role": "user", "content": ai.SUMMARY_PROMPT}], system, 900)
            if r:
                S["summary"] = r
        if S.get("summary"):
            st.markdown(S["summary"])

    elif mode == "Hỏi AI":
        chat = S.setdefault("chat", [])
        for m in chat:
            with st.chat_message(m["role"]):
                st.markdown(m["content"])
        with st.form(f"ask_{video_id}", clear_on_submit=True):
            q = st.text_input("Câu hỏi của bạn", placeholder="Ví dụ: cụm “carry on” trong video nghĩa là gì?")
            sent = st.form_submit_button("Gửi")
        if sent and q.strip():
            chat.append({"role": "user", "content": q.strip()})
            with st.spinner("AI đang trả lời…"):
                a = run_ai("chat", chat[-9:], system, 800)   # 9 tin cuối luôn bắt đầu bằng tin của người học
            if a:
                chat.append({"role": "assistant", "content": a})
                st.rerun(scope="fragment")
            else:
                chat.pop()

    elif mode == "AI hỏi":
        quiz = S.setdefault("quiz", {"q": None, "fb": None, "asked": []})
        if st.button("Câu hỏi mới", key=f"newq_{video_id}"):
            prev = "; ".join(quiz["asked"][-5:]) or "(chưa có)"
            with st.spinner("AI đang đặt câu hỏi…"):
                q = run_ai("quiz", [{"role": "user", "content": ai.QUIZ_PROMPT.format(prev=prev)}], system, 200)
            if q:
                quiz.update(q=q.strip(), fb=None)
                quiz["asked"].append(q.strip())
        if quiz["q"]:
            st.markdown(f"**{quiz['q']}**")
            with st.form(f"quizf_{video_id}"):
                ans = st.text_area("Câu trả lời của bạn (tiếng Anh)", height=100)
                ok = st.form_submit_button("Nộp bài")
            if ok and ans.strip():
                with st.spinner("AI đang chấm…"):
                    fb = run_ai("quiz", [{"role": "user", "content": ai.QUIZ_FEEDBACK.format(q=quiz["q"], a=ans.strip())}],
                                system, 700)
                if fb:
                    quiz["fb"] = fb
            if quiz["fb"]:
                st.markdown(quiz["fb"])

    elif mode == "Tập nói":
        cands = [i for i, l in enumerate(lines) if 4 <= len(l["text"].split()) <= 22]
        if not cands:
            st.info("Không có câu nào đủ dài để tập đọc.")
            return
        key = f"sp_{video_id}"
        if st.button("🎲 Câu ngẫu nhiên", key=f"rnd_{video_id}"):
            st.session_state[key] = random.choice(cands)
        idx = st.selectbox("Chọn câu để đọc", cands, key=key,
                           format_func=lambda i: f"{fmt(lines[i]['t'])}  {lines[i]['text']}")
        target = lines[idx]["text"]
        st.markdown(f"#### {target}")
        audio = st.audio_input("Bấm mic, đọc câu trên rồi bấm dừng", key=f"rec_{video_id}_{idx}")
        if audio is not None:
            data = audio.getvalue()
            cache = S.setdefault("speak", {})
            h = hashlib.md5(data).hexdigest()
            if h not in cache:
                try:
                    with st.spinner("Đang nhận giọng nói…"):
                        spend_call()
                        heard = ai.transcribe(secret("GROQ_API_KEY"), data)
                    score, md, missed = ai.compare_words(target, heard)
                    with st.spinner("AI đang nhận xét…"):
                        fb = run_ai("speak", [{"role": "user", "content": ai.SPEAK_FEEDBACK.format(
                            t=target, h=heard or "(không nghe được gì)", m=", ".join(missed) or "(không có)")}],
                            ai.TUTOR, 600)
                    cache[h] = {"heard": heard, "score": score, "md": md, "fb": fb}
                except Exception as e:
                    st.error(f"Lỗi: {e}")
            r = cache.get(h)
            if r:
                st.metric("Độ khớp với câu gốc", f"{r['score']}%")
                st.markdown("**Câu gốc** (đỏ = bị sót hoặc đọc khác): " + r["md"])
                st.markdown("**Máy nghe được:** " + (r["heard"] or "—"))
                if r["fb"]:
                    st.markdown(r["fb"])
    else:
        st.caption("Chọn một chế độ ở trên: Tóm tắt, Tập nói, Hỏi AI hoặc AI hỏi.")


# --- Thanh bên: chọn kênh + video --------------------------------------------------
with st.sidebar:
    st.header('🗣️ Learning English through Youtube & AI')
    st.subheader("Chọn video:")
    channels = load_channels()
    channels = sorted(channels, key=lambda x: x['name'])
    chan = st.selectbox(":red[Kênh Youtube]", channels, format_func=lambda c: f"{channels.index(c) + 1}🔸 {c['name']}", index=0)
    vid = None
    try:
        vids = latest_videos(chan["id"], secret("YT_API_KEY"))
        vid = st.selectbox(":blue[5 video mới nhất của kênh]", vids, format_func=lambda v: f"{vids.index(v) + 1}▫️ {v['title']}",
                           index=None, placeholder="Chọn video…")
    except Exception as e:
        st.error(f"Không tải được danh sách video: {e}")

# --- Màn hình chính ----------------------------------------------------------------
if not vid:
    st.image(POSTER)
    st.info("Mở menu ≡ ở góc trên bên trái để chọn kênh và video.")
else:
    lines, label, msg = [], "", ""
    with st.spinner("Đang tải phụ đề…"):
        try:
            lines, label = get_captions(vid["id"], secret("PROXY_URL"), secret("COOKIES"))
        except Exception as e:
            detail = str(e)
            msg = "Không lấy được phụ đề.\n" + detail
            if any(k in detail.lower() for k in ("sign in", "bot", "block", "rỗng", "429")):
                msg += ("\n\nCó vẻ YouTube đang chặn IP của máy chủ này. Hãy chạy app trên máy tính nhà bạn, "
                        "hoặc cấu hình PROXY_URL / COOKIES trong secrets.")
    render_html(build_html(vid["id"], lines, label, msg, self_resize=not HAS_IFRAME),
                "content" if HAS_IFRAME else 780)
    if not lines and st.button("Thử lại lấy phụ đề", key=f"retry_{vid['id']}"):
        st.rerun()                                   # lỗi không được lưu đệm nên bấm lại sẽ thử lại từ đầu

    tab_ai, tab_vocab = st.tabs(["Học với AI", "Từ vựng"])
    with tab_ai:
        ai_panel(vid["id"], vid["title"], lines)
    with tab_vocab:
        render_html(build_vocab_html(), 470)
