"""Lấy phụ đề tiếng Anh của video YouTube: thử yt-dlp trước, dự phòng youtube-transcript-api."""
import html
import json
import os
import re
import tempfile
import time
import xml.etree.ElementTree as ET

EN_KEYS = ["en", "en-US", "en-GB", "en-orig"]
# Thử lần lượt vài "kiểu máy khách" của YouTube: có video chỉ lấy được phụ đề bằng kiểu này mà không bằng kiểu kia.
CLIENT_SETS = [None, ["tv"], ["mweb"]]          # None = mặc định của yt-dlp


class NoCaptions(RuntimeError):
    """Video không có phụ đề tiếng Anh. langs = các ngôn ngữ phụ đề khác mà video có."""

    def __init__(self, msg, langs=()):
        super().__init__(msg)
        self.langs = set(langs)


def _clean(s: str) -> str:
    return " ".join(html.unescape(html.unescape(s or "")).split())


def parse_json3(text: str):
    if not text.strip():
        raise RuntimeError("YouTube trả về dữ liệu rỗng (thường do bị chặn IP)")
    out = []
    for e in json.loads(text).get("events", []):
        if "segs" not in e:
            continue
        t = _clean("".join(s.get("utf8", "") for s in e["segs"]))
        if t:
            out.append({"t": round(e.get("tStartMs", 0) / 1000, 2), "text": t})
    return out


def parse_srv1(text: str):
    if not text.strip():
        raise RuntimeError("YouTube trả về dữ liệu rỗng (thường do bị chặn IP)")
    out = []
    for n in ET.fromstring(text).iter("text"):
        t = _clean(n.text)
        if t:
            out.append({"t": round(float(n.get("start", 0)), 2), "text": t})
    return out


def _vtt_time(t: str) -> float:
    p = t.replace(",", ".").split(":")
    p = [float(x) for x in p]
    return sum(v * m for v, m in zip(reversed(p), (1, 60, 3600)))


def parse_vtt(text: str):
    if not text.strip():
        raise RuntimeError("YouTube trả về dữ liệu rỗng (thường do bị chặn IP)")
    out = []
    for block in re.split(r"\n\s*\n", text.replace("\r", "")):
        rows = block.split("\n")
        for i, r in enumerate(rows):
            m = re.match(r"\s*((?:\d+:)?\d+:\d+[.,]\d+)\s*-->", r)
            if m:
                t = _clean(re.sub(r"<[^>]+>", "", " ".join(rows[i + 1:])))
                if t and (not out or out[-1]["text"] != t):
                    out.append({"t": round(_vtt_time(m.group(1)), 2), "text": t})
                break
    return out


PARSERS = {"json3": parse_json3, "srv1": parse_srv1, "vtt": parse_vtt}


def pick_track(info: dict):
    """Ưu tiên phụ đề có sẵn, sau đó mới tới phụ đề tự động; chỉ lấy tiếng Anh."""
    for pool, label in ((info.get("subtitles") or {}, "có sẵn"), (info.get("automatic_captions") or {}, "tự động")):
        for key in EN_KEYS + [k for k in pool if k.startswith("en")]:
            if pool.get(key):
                return pool[key], label, key
    return None


def _download(ydl, url):
    for i in range(3):                        # YouTube thỉnh thoảng trả 429 (quá nhiều yêu cầu): chờ rồi thử lại
        try:
            return ydl.urlopen(url).read().decode("utf-8", "replace")
        except Exception as e:
            if "429" in str(e) and i < 2:
                time.sleep(1.5 * (i + 1))
                continue
            raise


def via_ytdlp(video_id, proxy_url="", cookies_text="", clients=None):
    import yt_dlp

    opts = {"skip_download": True, "quiet": True, "no_warnings": True, "no_color": True, "noplaylist": True,
            "ignore_no_formats_error": True, "socket_timeout": 20}
    if proxy_url:
        opts["proxy"] = proxy_url
    if clients:
        opts["extractor_args"] = {"youtube": {"player_client": clients}}
    cookie_path = None
    if cookies_text:
        fd, cookie_path = tempfile.mkstemp(suffix=".txt")
        with os.fdopen(fd, "w") as f:
            f.write(cookies_text)
        opts["cookiefile"] = cookie_path
    try:
        with yt_dlp.YoutubeDL(opts) as ydl:
            info = ydl.extract_info("https://www.youtube.com/watch?v=" + video_id, download=False)
            picked = pick_track(info)
            if not picked:
                manual = sorted((info.get("subtitles") or {}).keys())
                orig = sorted(k for k in (info.get("automatic_captions") or {}) if k.endswith("-orig"))
                raise NoCaptions("video không có phụ đề tiếng Anh", manual + orig)
            fmts, label, key = picked
            by_ext = {f.get("ext"): f for f in fmts}
            last = None
            for ext in ("json3", "srv1", "vtt"):
                if ext not in by_ext:
                    continue
                try:
                    lines = PARSERS[ext](_download(ydl, by_ext[ext]["url"]))
                    if lines:
                        return lines, f"{label} · {key} · yt-dlp" + (f" ({'+'.join(clients)})" if clients else "")
                    last = RuntimeError("phụ đề tải về bị rỗng")
                except Exception as e:
                    last = e
            raise last or RuntimeError("không có định dạng phụ đề đọc được")
    finally:
        if cookie_path and os.path.exists(cookie_path):
            os.remove(cookie_path)


def via_transcript_api(video_id, proxy_url=""):
    from youtube_transcript_api import YouTubeTranscriptApi

    cfg = None
    if proxy_url:
        from youtube_transcript_api.proxies import GenericProxyConfig
        cfg = GenericProxyConfig(http_url=proxy_url, https_url=proxy_url)
    tl = YouTubeTranscriptApi(proxy_config=cfg).list(video_id)
    try:
        tr = tl.find_transcript(["en", "en-US", "en-GB"])
    except Exception:
        tr = next(iter(tl))
    lines = [{"t": round(s["start"], 2), "text": _clean(s["text"])} for s in tr.fetch().to_raw_data() if _clean(s["text"])]
    if not lines:
        raise RuntimeError("phụ đề rỗng")
    return lines, ("tự động" if tr.is_generated else "có sẵn") + f" · {tr.language_code} · transcript-api"


def _short(e):
    return f"{type(e).__name__}: {str(e).strip()[:220]}"


def fetch_captions(video_id, proxy_url="", cookies_text=""):
    errs, langs, no_caps = [], set(), 0
    for clients in CLIENT_SETS:
        name = "yt-dlp" + (f" [{'+'.join(clients)}]" if clients else "")
        try:
            return via_ytdlp(video_id, proxy_url, cookies_text, clients)
        except NoCaptions as e:
            if e.langs:                       # video có phụ đề nhưng không phải tiếng Anh: thử kiểu khác cũng vô ích
                raise RuntimeError(f"Video không có phụ đề tiếng Anh. Phụ đề có sẵn: {', '.join(sorted(e.langs))}.")
            no_caps += 1
            errs.append(f"{name}: không thấy phụ đề nào")
        except Exception as e:
            errs.append(f"{name}: {_short(e)}")
    try:
        return via_transcript_api(video_id, proxy_url)
    except Exception as e:
        errs.append(f"transcript-api: {_short(e)}")
    if no_caps == len(CLIENT_SETS):
        raise RuntimeError("Video này không có phụ đề (kể cả phụ đề tự động).\n" + "\n".join(errs))
    raise RuntimeError("\n".join(errs))
    