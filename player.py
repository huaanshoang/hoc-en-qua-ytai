"""Khung video YouTube + phụ đề đồng bộ.
Tra từ (thẻ nổi, không làm đổi chiều cao), lặp câu, chế độ Hiện/Mờ/Ẩn, lưu từ vào localStorage."""
import json
import re

TEMPLATE = r"""<!doctype html>
<html><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<style>
:root{--card:#fbfcfa;--ink:#1b2a2f;--muted:#5d6b6f;--line:#d3dad4;--accent:#0f6b63;--mark:#ffe08a;--err:#b3261e;--tint:rgba(15,107,99,.09)}
@media (prefers-color-scheme:dark){:root{--card:#1a2527;--ink:#e6ece8;--muted:#97a6a4;--line:#2c3b3d;--accent:#5fd1c4;--mark:#5a4a12;--err:#ff8a80;--tint:rgba(95,209,196,.12)}}
*{box-sizing:border-box;-webkit-tap-highlight-color:transparent}
body{margin:0;font:16px/1.45 -apple-system,BlinkMacSystemFont,"Segoe UI",Roboto,sans-serif;color:var(--ink);background:transparent}
.vn{font-family:-apple-system,BlinkMacSystemFont,"Segoe UI",Roboto,"Helvetica Neue",Arial,sans-serif}
.ratio{position:relative;width:100%;max-width:720px;margin:0 auto;aspect-ratio:16/9;background:#000;border-radius:10px;overflow:hidden}
#player,#player iframe,#poster{position:absolute;inset:0;width:100%;height:100%;border:0}
#poster{object-fit:cover;z-index:1;pointer-events:none}
#ph{position:absolute;inset:0;z-index:2;display:grid;place-items:end center;pointer-events:none;color:#fff;font-size:.95rem;padding:0 12px 10px;background:linear-gradient(to bottom,transparent 55%,rgba(0,0,0,.72))}
.sub{margin-top:8px;background:var(--card);border:1px solid var(--line);border-radius:12px;overflow:hidden}
.head{flex:none;display:flex;align-items:center;justify-content:space-between;padding:6px 8px 6px 12px}
button{font:inherit;border:1px solid var(--line);background:transparent;color:var(--accent);border-radius:8px;padding:6px 12px;min-height:36px}
button:active{background:var(--line)}
button.on{background:var(--accent);color:var(--card);border-color:var(--accent)}
#sbody{position:relative;border-top:1px solid var(--line)}
.bar{flex:none;display:flex;align-items:center;justify-content:space-between;gap:8px;padding:4px 12px;font-size:.76rem;color:var(--muted);border-bottom:1px solid var(--line)}
.bar button{min-height:26px;padding:1px 10px;font-size:.78rem;flex:none}
#subs{height:270px;overflow-y:auto;-webkit-overflow-scrolling:touch;position:relative}
.line{display:flex;gap:8px;align-items:flex-start;padding:7px 8px 7px 12px;font:1.05rem/1.45 Georgia,"Times New Roman",serif}
.line time{flex:none;width:2.9em;font:.78rem/2 -apple-system,sans-serif;color:var(--accent);cursor:pointer;text-decoration:underline dotted}
.txt{flex:1;min-width:0}
.line.on{background:var(--mark)}
.w{border-radius:3px;cursor:pointer}
.w.sel{background:var(--tint);outline:1px solid var(--accent)}
.sv{border-bottom:2px solid var(--accent)}
.lp{flex:none;width:34px;min-height:30px;padding:0;font-size:1rem;line-height:1;opacity:.6}
.line.looping .lp{opacity:1;background:var(--accent);color:var(--card);border-color:var(--accent)}
#subs.hid .line:not(.rev) .txt{filter:blur(7px);user-select:none;-webkit-user-select:none;cursor:pointer}
.msg{padding:14px 12px;color:var(--err);white-space:pre-line;word-break:break-word}
</style></head>
<body><div id="app">
  <div class="ratio"><div id="player"></div><img id="poster" alt=""><div id="ph">Đang tải video…</div></div>
  <div class="sub">
    <div class="head"><b>Phụ đề</b><button id="mode" type="button">Phụ đề: Hiện</button></div>
    <div id="sbody">
      <div class="bar"><span id="barl"></span><button id="stop" type="button" style="display:none">Dừng lặp</button></div>
      <div id="subs"></div>
    </div>
  </div>
</div>
<script>
const VID = "__VID__", LINES = __LINES__, LABEL = __LABEL__, MSG = __MSG__, SELF_RESIZE = __SELF__;
const $ = id => document.getElementById(id);
const esc = s => s.replace(/[&<>"]/g, c => ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;'}[c]));
const fmt = s => Math.floor(s/60) + ':' + String(Math.floor(s%60)).padStart(2,'0');
let mode = 0;
function setFrameH(h){
  try{
    const f = window.frameElement; if(!f) return;
    const old = f.getBoundingClientRect().height;
    f.style.height = h + 'px';
    let a = f.parentElement;                       // khung bọc của Streamlit cũng phải đổi theo, nếu không sẽ chừa trống/đè lên phần dưới
    for(let i = 0; i < 3 && a && a.tagName !== 'BODY'; i++, a = a.parentElement){
      if(Math.abs(a.getBoundingClientRect().height - old) <= 2) a.style.height = h + 'px'; else break;
    }
  }catch(e){}
}
let lastH = 0;
function fit(){
  if(!SELF_RESIZE) return;          // st.iframe(height="content") tự đo và co khung
  const h = Math.ceil($('app').getBoundingClientRect().height) + 8;
  if(h !== lastH){ lastH = h; setFrameH(h); }
}

/* ---------- Hộp thoại tra từ: dựng ở trang cha để phủ toàn màn hình (dự phòng: trong khung này) ---------- */
let dDoc = document;
try{ if(window.parent && window.parent.document && window.parent.document.body) dDoc = window.parent.document; }catch(e){ dDoc = document; }
function isDarkPage(){
  try{
    const el = dDoc.querySelector('.stApp') || dDoc.body;
    const c = (dDoc.defaultView || window).getComputedStyle(el).backgroundColor.match(/[\d.]+/g).map(Number);
    if(c.length < 3 || (c.length > 3 && c[3] === 0)) throw 0;
    return (0.299*c[0] + 0.587*c[1] + 0.114*c[2]) < 128;
  }catch(e){ return matchMedia('(prefers-color-scheme:dark)').matches; }
}
function buildDialog(){
  const old = dDoc.getElementById('hta-dlg'); if(old) old.remove();
  const dark = isDarkPage();
  const host = dDoc.createElement('div'); host.id = 'hta-dlg';
  host.setAttribute('style', dark
    ? '--bg:#1f2b2d;--ink:#e6ece8;--muted:#a3b2b0;--line:#34484a;--accent:#5fd1c4'
    : '--bg:#fbfcfa;--ink:#1b2a2f;--muted:#5d6b6f;--line:#d3dad4;--accent:#0f6b63');
  host.innerHTML = `<style>
#hta-dlg{display:none;position:fixed;inset:0;z-index:2147483000;color:var(--ink);font:16px/1.5 -apple-system,BlinkMacSystemFont,"Segoe UI",Roboto,"Helvetica Neue",Arial,sans-serif}
#hta-dlg.open{display:flex;align-items:center;justify-content:center}
#hta-dlg *{box-sizing:border-box}
#hta-dlg .bk{position:absolute;inset:0;background:rgba(0,0,0,.55)}
#hta-dlg .cd{position:relative;width:min(440px,calc(100vw - 28px));max-height:calc(100vh - 60px);max-height:calc(100dvh - 60px);overflow-y:auto;
  background:var(--bg);border:1px solid var(--line);border-radius:16px;box-shadow:0 14px 44px rgba(0,0,0,.5);padding:14px 16px 18px}
#hta-dlg .top{display:flex;align-items:center;gap:8px}
#hta-dlg .w{font:700 1.6rem/1.2 Georgia,"Times New Roman",serif;word-break:break-word}
#hta-dlg button{font:inherit;color:var(--accent);background:transparent;border:1px solid var(--line);border-radius:10px;cursor:pointer}
#hta-dlg .ic{flex:none;width:44px;height:44px;padding:0;font-size:1.15rem}
#hta-dlg .x{margin-left:auto}
#hta-dlg .mean{margin-top:10px;font-size:1.3rem;line-height:1.4}
#hta-dlg .det{margin-top:6px;color:var(--muted);font-size:.95rem;white-space:pre-line}
#hta-dlg .ctx{margin-top:12px;padding-top:10px;border-top:1px solid var(--line);color:var(--muted);font:italic 1rem/1.45 Georgia,"Times New Roman",serif}
#hta-dlg .sentbtn{margin-top:10px;min-height:40px;padding:4px 14px}
#hta-dlg .sentout{margin-top:8px;white-space:pre-line}
#hta-dlg .save{display:block;width:100%;min-height:50px;margin-top:16px;font-size:1.05rem;border-color:var(--accent)}
#hta-dlg .save.on{background:var(--accent);color:var(--bg)}
#hta-dlg .save:disabled{opacity:.5}
</style><div class="bk"></div>
<div class="cd" role="dialog" aria-modal="true" aria-labelledby="hta-w">
  <div class="top"><span class="w" id="hta-w"></span>
    <button class="ic spk" type="button" aria-label="Nghe phát âm">🔊</button>
    <button class="ic x" type="button" aria-label="Đóng">✕</button></div>
  <div class="mean"></div><div class="det"></div><div class="ctx"></div>
  <button class="sentbtn" type="button">Dịch cả câu</button><div class="sentout"></div>
  <button class="save" type="button" disabled>Lưu từ</button>
</div>`;
  dDoc.body.appendChild(host);
  const q = sel => host.querySelector(sel);
  return {host, word:q('.w'), spk:q('.spk'), x:q('.x'), bk:q('.bk'), mean:q('.mean'), det:q('.det'),
          ctx:q('.ctx'), sentbtn:q('.sentbtn'), sentout:q('.sentout'), save:q('.save')};
}
const dlg = buildDialog();

/* ảnh bìa trong lúc chờ video */
const poster = $('poster');
poster.onerror = () => { poster.onerror = null; poster.src = 'https://i.ytimg.com/vi/' + VID + '/hqdefault.jpg'; };
poster.src = 'https://i.ytimg.com/vi_webp/' + VID + '/hq720.webp';
const hide = () => { poster.style.display = 'none'; $('ph').style.display = 'none'; };
setTimeout(hide, 6000);

/* trình phát YouTube */
let player = null;
window.onYouTubeIframeAPIReady = () => {
  player = new YT.Player('player', {videoId: VID, playerVars: {playsinline:1, rel:0, modestbranding:1},
    events: {onStateChange: e => { if([1,3,5].includes(e.data)) hide(); }}});
};
const ytS = document.createElement('script'); ytS.src = 'https://www.youtube.com/iframe_api'; document.head.appendChild(ytS);

/* ---------- Phụ đề: mỗi từ là một nút tra nghĩa ---------- */
function wrapWords(text){
  return text.split(/(\s+)/).map(tok => {
    if(!tok.trim()) return tok;
    const m = tok.match(/^([^\p{L}\p{N}]*)(.*[\p{L}\p{N}])([^\p{L}\p{N}]*)$/u);
    return m ? esc(m[1]) + '<span class="w" data-w="' + esc(m[2]) + '">' + esc(m[2]) + '</span>' + esc(m[3]) : esc(tok);
  }).join('');
}
const box = $('subs'); let active = -1, lastTouch = 0, loop = null;
if(LINES.length){
  box.innerHTML = LINES.map((l,i) =>
    `<div class="line" data-i="${i}"><time>${fmt(l.t)}</time><span class="txt">${wrapWords(l.text)}</span>` +
    `<button class="lp" type="button" aria-label="Lặp câu này">↻</button></div>`).join('');
}else{
  box.innerHTML = '<div class="msg vn">' + esc(MSG || 'Video này không có phụ đề.') + '</div>';
  $('mode').disabled = true;
}

/* ---------- Tra nghĩa (Google dịch, dự phòng MyMemory) ---------- */
const cache = new Map();
async function translate(q){
  if(cache.has(q)) return cache.get(q);
  let res = null;
  try{
    const r = await fetch('https://translate.googleapis.com/translate_a/single?client=gtx&sl=en&tl=vi&hl=vi&dt=t&dt=bd&q=' + encodeURIComponent(q));
    const j = await r.json();
    const text = (j[0] || []).map(x => x[0]).join('');
    const detail = (j[1] || []).slice(0,3).map(d => d[0] + ': ' + (d[1] || []).slice(0,4).join(', ')).join('\n');
    if(text) res = {text, detail};
  }catch(e){}
  if(!res){
    const r = await fetch('https://api.mymemory.translated.net/get?langpair=en|vi&q=' + encodeURIComponent(q));
    const j = await r.json();
    const text = j.responseData && j.responseData.translatedText;
    if(!text) throw new Error('empty');
    res = {text, detail:''};
  }
  cache.set(q, res); return res;
}
let selEl = null, cur = {w:'', sent:'', mean:'', detail:''};
async function lookup(word, sent, el){
  if(selEl) selEl.classList.remove('sel');
  selEl = el; el.classList.add('sel');
  try{ player && player.pauseVideo && player.pauseVideo(); }catch(e){}
  cur = {w:word, sent, mean:'', detail:''};
  refreshSaveBtn();
  openDlg(); dlg.word.textContent = word; dlg.ctx.textContent = sent ? '“' + sent + '”' : '';
  dlg.mean.textContent = 'Đang tra…'; dlg.det.textContent = ''; dlg.sentout.textContent = '';
  dlg.sentbtn.style.display = sent ? '' : 'none';
  try{
    const r = await translate(word);
    if(cur.w !== word) return;
    cur.mean = r.text; cur.detail = r.detail; refreshSaveBtn();
    dlg.mean.textContent = r.text; dlg.det.textContent = r.detail;
  }catch(e){ if(cur.w === word) dlg.mean.textContent = 'Không tra được, hãy kiểm tra kết nối mạng.'; }
}
dlg.sentbtn.addEventListener('click', async () => {
  const sent = cur.sent; if(!sent) return;
  dlg.sentout.textContent = 'Đang dịch…';
  try{ dlg.sentout.textContent = (await translate(sent)).text; }
  catch(e){ dlg.sentout.textContent = 'Không dịch được.'; }
});
function openDlg(){ dlg.host.classList.add('open'); }
function closeDlg(){ dlg.host.classList.remove('open'); if(selEl) selEl.classList.remove('sel'); }
dlg.x.addEventListener('click', closeDlg); dlg.bk.addEventListener('click', closeDlg);
const onKey = e => { if(e.key === 'Escape') closeDlg(); };
const keyDocs = [...new Set([document, dDoc])];
keyDocs.forEach(d => d.addEventListener('keydown', onKey));
window.addEventListener('pagehide', () => {          // đổi video: dọn hộp thoại và phím tắt ở trang cha
  keyDocs.forEach(d => d.removeEventListener('keydown', onKey));
  try{ dlg.host.remove(); }catch(e){}
});
if(!('speechSynthesis' in window)) dlg.spk.style.display = 'none';
dlg.spk.addEventListener('click', () => {
  try{ speechSynthesis.cancel(); const u = new SpeechSynthesisUtterance(cur.w); u.lang = 'en-US'; u.rate = .9; speechSynthesis.speak(u); }catch(e){}
});

/* ---------- Lưu từ (localStorage, dùng chung với tab Từ vựng) ---------- */
const KEY = 'hta_vocab_v1'; let mem = [], noteTimer;
function loadVocab(){ try{ const j = localStorage.getItem(KEY); mem = j ? JSON.parse(j) : mem; }catch(e){} return mem; }
function saveVocab(a){ mem = a; try{ localStorage.setItem(KEY, JSON.stringify(a)); return true; }catch(e){ return false; } }
const norm = w => w.toLowerCase();
const isSaved = w => loadVocab().some(v => norm(v.w) === norm(w));
function note(t){ $('barl').textContent = t; clearTimeout(noteTimer); noteTimer = setTimeout(updateBar, 3000); }
function refreshSaveBtn(){
  const b = dlg.save, saved = cur.w && isSaved(cur.w);
  b.disabled = !cur.w || (!saved && !cur.mean);
  b.textContent = saved ? '✓ Đã lưu' : 'Lưu từ';
  b.classList.toggle('on', !!saved);
}
function markSaved(){
  const set = new Set(loadVocab().map(v => norm(v.w)));
  box.querySelectorAll('.w').forEach(el => el.classList.toggle('sv', set.has(norm(el.dataset.w))));
}
dlg.save.addEventListener('click', () => {
  if(!cur.w) return;
  let all = loadVocab().slice();
  if(isSaved(cur.w)) all = all.filter(v => norm(v.w) !== norm(cur.w));
  else all.unshift({w:cur.w, m:cur.mean, s:cur.sent, vid:VID, ts:Date.now()});
  if(!saveVocab(all)) note('Trình duyệt chặn lưu trữ: từ chỉ giữ tạm trong phiên này');
  refreshSaveBtn(); markSaved();
});
window.addEventListener('storage', e => { if(e.key === KEY || e.key === null){ refreshSaveBtn(); markSaved(); } });

/* ---------- Lặp một câu ---------- */
function lineEnd(i){
  const nxt = LINES[i+1];
  if(nxt) return nxt.t;
  let d = 1e9; try{ d = player.getDuration() || d; }catch(e){}
  return Math.min(LINES[i].t + 5, d);
}
function updateBar(){
  $('barl').textContent = loop ? '↻ Đang lặp câu lúc ' + fmt(loop.start)
    : (LINES.length ? 'chạm từ để tra · chạm giờ để tua · ↻ để lặp' : '');
  $('stop').style.display = loop ? '' : 'none';
  box.querySelectorAll('.line.looping').forEach(e => e.classList.remove('looping'));
  if(loop && box.children[loop.i]) box.children[loop.i].classList.add('looping');
}
function stopLoop(){ loop = null; updateBar(); }
function toggleLoop(i){
  if(loop && loop.i === i){ stopLoop(); return; }
  loop = {i, start: LINES[i].t, end: lineEnd(i)};
  if(player && player.seekTo){ player.seekTo(loop.start, true); player.playVideo(); }
  updateBar();
}
$('stop').addEventListener('click', stopLoop);
setInterval(() => {
  if(!loop || !player || !player.getCurrentTime) return;
  const t = player.getCurrentTime();
  if(t > loop.end + 1.5 || t < loop.start - 1.5) stopLoop();
  else if(t >= loop.end - 0.06) player.seekTo(loop.start, true);
}, 80);

/* ---------- Chạm vào phụ đề ---------- */
box.addEventListener('click', e => {
  const lineEl = e.target.closest('.line'); if(!lineEl) return;
  const i = +lineEl.dataset.i;
  if(e.target.closest('.lp')){ toggleLoop(i); return; }
  if(box.classList.contains('hid') && !lineEl.classList.contains('rev')){ lineEl.classList.add('rev'); return; }
  const w = e.target.closest('.w');
  if(w){ lookup(w.dataset.w, LINES[i].text, w); return; }
  if(loop && loop.i !== i) stopLoop();
  if(player && player.seekTo){ player.seekTo(LINES[i].t, true); player.playVideo(); }
});
['touchstart','wheel'].forEach(ev => box.addEventListener(ev, () => lastTouch = Date.now(), {passive:true}));

/* ---------- Chế độ phụ đề: Hiện → Mờ → Ẩn ---------- */
const MODES = ['Hiện', 'Mờ', 'Ẩn'];
function setMode(m){
  mode = m;
  $('mode').textContent = 'Phụ đề: ' + MODES[m];
  $('mode').classList.toggle('on', m > 0);
  box.classList.toggle('hid', m === 1);
  box.querySelectorAll('.rev').forEach(e => e.classList.remove('rev'));
  $('sbody').style.display = m === 2 ? 'none' : '';
  if(m === 2) closeDlg();
  fit();
}
$('mode').addEventListener('click', () => setMode((mode + 1) % 3));

/* ---------- Tô sáng câu đang phát ---------- */
setInterval(() => {
  if(!LINES.length || !player || !player.getCurrentTime) return;
  const now = player.getCurrentTime();
  let lo = 0, hi = LINES.length - 1, idx = -1;
  while(lo <= hi){ const m = (lo+hi) >> 1; if(LINES[m].t <= now){ idx = m; lo = m+1; } else hi = m-1; }
  if(idx === active) return;
  if(box.children[active]) box.children[active].classList.remove('on');
  active = idx;
  const el = box.children[idx]; if(!el) return;
  el.classList.add('on');
  if(Date.now() - lastTouch > 4000 && mode !== 2)
    box.scrollTo({top: el.offsetTop - box.clientHeight/2 + el.clientHeight/2, behavior:'smooth'});
}, 250);
updateBar(); markSaved();
if(window.ResizeObserver) new ResizeObserver(fit).observe($('app'));
fit(); 
</script></body></html>"""


def build_html(video_id: str, lines: list, label: str = "", message: str = "", self_resize: bool = True) -> str:
    if not re.fullmatch(r"[\w-]{11}", video_id):
        raise ValueError("Mã video không hợp lệ")

    def js(obj):  # nhúng JSON an toàn vào thẻ <script>
        return (json.dumps(obj, ensure_ascii=False)
                .replace("</", "<\\/").replace("\u2028", "\\u2028").replace("\u2029", "\\u2029"))

    return (TEMPLATE.replace("__VID__", video_id).replace("__LINES__", js(lines))
            .replace("__LABEL__", js(label)).replace("__MSG__", js(message))
            .replace("__SELF__", "true" if self_resize else "false"))
            