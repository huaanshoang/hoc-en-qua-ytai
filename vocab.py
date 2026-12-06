"""Tab Từ vựng: danh sách, ôn tập bằng thẻ, sao lưu CSV. Đọc cùng localStorage với khung phát."""

HTML = r"""<!doctype html>
<html><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<style>
:root{--card:#fbfcfa;--ink:#1b2a2f;--muted:#5d6b6f;--line:#d3dad4;--accent:#0f6b63}
@media (prefers-color-scheme:dark){:root{--card:#1a2527;--ink:#e6ece8;--muted:#97a6a4;--line:#2c3b3d;--accent:#5fd1c4}}
*{box-sizing:border-box;-webkit-tap-highlight-color:transparent}
body{margin:0;font:16px/1.45 -apple-system,BlinkMacSystemFont,"Segoe UI",Roboto,"Helvetica Neue",Arial,sans-serif;color:var(--ink);background:transparent}
.sub{background:var(--card);border:1px solid var(--line);border-radius:12px;overflow:hidden}
.head{display:flex;align-items:center;justify-content:space-between;padding:8px 8px 8px 12px;border-bottom:1px solid var(--line)}
button{font:inherit;border:1px solid var(--line);background:transparent;color:var(--accent);border-radius:8px;padding:6px 12px;min-height:36px}
button:active{background:var(--line)}
button.on{background:var(--accent);color:var(--card);border-color:var(--accent)}
.bar{display:flex;align-items:center;justify-content:space-between;gap:8px;padding:5px 12px;font-size:.78rem;color:var(--muted);border-bottom:1px solid var(--line)}
.bar button{min-height:26px;padding:1px 10px;font-size:.78rem}
#vlist{height:360px;overflow-y:auto;-webkit-overflow-scrolling:touch}
.vi{display:flex;gap:8px;align-items:flex-start;padding:8px 8px 8px 12px;border-top:1px solid var(--line)}
.vi:first-child{border-top:0}
.vi .tx{flex:1;min-width:0}
.dd{margin-top:2px;color:var(--muted);font:.95rem/1.4 Georgia,"Times New Roman",serif}
.vi button{flex:none;min-height:30px;padding:2px 10px}
#vcard{height:360px;overflow-y:auto}
.rc{padding:22px 12px;text-align:center}
.rw{font:700 1.6rem Georgia,"Times New Roman",serif;margin-bottom:10px}
.vn{font-family:-apple-system,BlinkMacSystemFont,"Segoe UI",Roboto,"Helvetica Neue",Arial,sans-serif}
.rm{font-size:1.15rem;margin:6px 0}
.rs{color:var(--muted);font:1rem/1.45 Georgia,serif;margin:6px 0 14px}
.rb{display:flex;gap:10px;justify-content:center;flex-wrap:wrap}.rb button{min-width:96px}
.empty{padding:16px 12px;color:var(--muted);font-size:.9rem}
</style></head>
<body><div class="sub">
  <div class="head"><b>Từ vựng <span id="vcount">(0)</span></b><button id="vreview" type="button">Ôn tập</button></div>
  <div class="bar"><span id="vmsg">Lưu trong trình duyệt này</span>
    <span style="display:flex;gap:6px"><button id="vcsv" type="button">Tải CSV</button><button id="vcopy" type="button">Sao chép</button></span></div>
  <div id="vlist"></div><div id="vcard" style="display:none"></div>
</div>
<script>
const $ = id => document.getElementById(id);
const esc = s => String(s == null ? '' : s).replace(/[&<>"]/g, c => ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;'}[c]));
const KEY = 'hta_vocab_v1'; let mem = [], review = false;
function loadVocab(){ try{ const j = localStorage.getItem(KEY); mem = j ? JSON.parse(j) : mem; }catch(e){} return mem; }
function saveVocab(a){ mem = a; try{ localStorage.setItem(KEY, JSON.stringify(a)); }catch(e){} }
let msgTimer;
function say(t){ $('vmsg').textContent = t; clearTimeout(msgTimer); msgTimer = setTimeout(() => $('vmsg').textContent = 'Lưu trong trình duyệt này', 2500); }

function render(){
  const all = loadVocab();
  $('vcount').textContent = '(' + all.length + ')';
  $('vreview').textContent = review ? 'Thoát ôn' : 'Ôn tập'; $('vreview').classList.toggle('on', review);
  $('vlist').style.display = review ? 'none' : ''; $('vcard').style.display = review ? '' : 'none';
  if(review){ renderCard(); return; }
  $('vlist').innerHTML = all.length ? all.map((v,i) =>
    `<div class="vi"><div class="tx"><b>${esc(v.w)}</b> — ${esc(v.m)}<div class="dd">${esc(v.s)}</div></div>` +
    `<button type="button" data-del="${i}" aria-label="Xóa từ này">✕</button></div>`).join('')
    : '<div class="empty">Chưa có từ nào. Chạm một từ trong phụ đề rồi bấm “Lưu từ”.</div>';
}
$('vlist').addEventListener('click', e => {
  const b = e.target.closest('[data-del]'); if(!b) return;
  const all = loadVocab().slice(); all.splice(+b.dataset.del, 1); saveVocab(all); render();
});

/* Ôn tập bằng thẻ học */
let deck = [], di = 0, flipped = false, known = 0, total = 0;
function shuffle(a){ for(let i = a.length - 1; i > 0; i--){ const j = Math.floor(Math.random() * (i+1)); [a[i], a[j]] = [a[j], a[i]]; } return a; }
$('vreview').addEventListener('click', () => {
  if(review){ review = false; render(); return; }
  const all = loadVocab();
  if(!all.length){ say('Chưa có từ nào để ôn'); return; }
  deck = shuffle(all.slice()); total = deck.length; di = 0; known = 0; flipped = false; review = true; render();
});
function renderCard(){
  const c = $('vcard');
  if(di >= deck.length){
    c.innerHTML = `<div class="rc"><div class="rw vn">🎉 Xong rồi!</div><div class="rm">Đã nhớ ${known}/${total} từ</div>` +
      `<div class="rb"><button type="button" data-act="again" class="on">Ôn lại</button></div></div>`; return;
  }
  const w = deck[di], head = `<div class="dd" style="text-align:center;margin-top:8px">Còn ${deck.length - di} thẻ</div>`;
  c.innerHTML = flipped
    ? `${head}<div class="rc"><div class="rw">${esc(w.w)}</div><div class="rm">${esc(w.m)}</div><div class="rs">${esc(w.s)}</div>` +
      `<div class="rb"><button type="button" data-act="no">Chưa nhớ</button><button type="button" data-act="yes" class="on">Đã nhớ</button></div></div>`
    : `${head}<div class="rc"><div class="rw">${esc(w.w)}</div>` +
      `<div class="rb"><button type="button" data-act="spk">🔊</button><button type="button" data-act="flip" class="on">Lật thẻ</button></div></div>`;
}
$('vcard').addEventListener('click', e => {
  const b = e.target.closest('[data-act]'); if(!b) return;
  const a = b.dataset.act;
  if(a === 'flip') flipped = true;
  else if(a === 'spk'){ try{ speechSynthesis.cancel(); const u = new SpeechSynthesisUtterance(deck[di].w); u.lang = 'en-US'; u.rate = .9; speechSynthesis.speak(u); }catch(err){} return; }
  else if(a === 'yes'){ known++; di++; flipped = false; }
  else if(a === 'no'){ deck.push(deck[di]); di++; flipped = false; }
  else if(a === 'again'){ deck = shuffle(loadVocab().slice()); total = deck.length; di = 0; known = 0; flipped = false; }
  renderCard();
});

/* Sao lưu */
function csvText(){
  const rows = [['Từ','Nghĩa','Câu ví dụ','Video','Ngày lưu']].concat(loadVocab().map(v =>
    [v.w, v.m, v.s, 'https://youtu.be/' + v.vid, new Date(v.ts).toISOString().slice(0,10)]));
  return rows.map(r => r.map(c => '"' + String(c == null ? '' : c).replace(/"/g, '""') + '"').join(',')).join('\r\n');
}
$('vcsv').addEventListener('click', () => {
  if(!loadVocab().length){ say('Chưa có từ nào để tải'); return; }
  const blob = new Blob(['\ufeff' + csvText()], {type:'text/csv;charset=utf-8'});
  const a = document.createElement('a'); a.href = URL.createObjectURL(blob); a.download = 'tu_vung.csv';
  document.body.appendChild(a); a.click(); a.remove(); setTimeout(() => URL.revokeObjectURL(a.href), 3000);
  say('Đã tạo file tu_vung.csv');
});
$('vcopy').addEventListener('click', async () => {
  if(!loadVocab().length){ say('Chưa có từ nào để sao chép'); return; }
  const t = csvText();
  try{ await navigator.clipboard.writeText(t); say('Đã sao chép'); return; }catch(e){}
  const ta = document.createElement('textarea'); ta.value = t; ta.style.cssText = 'position:fixed;opacity:0';
  document.body.appendChild(ta); ta.select();
  try{ document.execCommand('copy'); say('Đã sao chép'); }catch(e){ say('Không sao chép được, hãy dùng Tải CSV'); }
  ta.remove();
});

/* tự cập nhật khi khung phát lưu từ mới (cùng localStorage) */
window.addEventListener('storage', e => { if(e.key === KEY || e.key === null){ if(review){ $('vcount').textContent = '(' + loadVocab().length + ')'; } else render(); } });
document.addEventListener('visibilitychange', () => { if(!document.hidden && !review) render(); });
render();
</script></body></html>"""


def build_vocab_html() -> str:
    return HTML