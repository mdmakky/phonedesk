"""Writes mockups.html: three looks for one layout. All data is made up."""
from pathlib import Path

THEMES = {
    "a": ("A · Light glass", "--bg:linear-gradient(135deg,#e8eef9,#f3ecf7 55%,#e9f3f4);--card:rgba(255,255,255,.72);--text:#1d1d1f;--dim:#6e6e73;--line:rgba(0,0,0,.07);--accent:#0071e3;--soft:rgba(0,0,0,.045)"),
    "b": ("B · Graphite dark", "--bg:#141416;--card:#1f1f22;--text:#f5f5f7;--dim:#98989d;--line:rgba(255,255,255,.08);--accent:#0a84ff;--soft:rgba(255,255,255,.06)"),
    "c": ("C · Soft white", "--bg:#f5f5f7;--card:#fff;--text:#1d1d1f;--dim:#6e6e73;--line:#e5e5ea;--accent:#1d1d1f;--soft:#f0f0f3"),
}
NOTES = [("Chat", "Ayesha", "Are we still on for 5 pm?"), ("Mail", "Design team", "Review notes are ready"),
         ("Calendar", "Standup", "Starts in 10 minutes")]
CHATS = [("AR", "Ayesha Rahman", "Are we still on for 5 pm?", "2:41"), ("TK", "Tanvir Karim", "Sent the file", "1:05"),
         ("MA", "Ma", "Call me when free", "Tue"), ("SN", "Sadia Noor", "Thanks!", "Mon")]


def window(key):
    name, css = THEMES[key]
    notes = "".join(f"<div class=note><small>{a}</small><b>{t}</b><span>{x}</span></div>" for a, t, x in NOTES)
    chats = "".join(f"<div class='chat{' on' if i == 0 else ''}'><i>{k}</i><div><b>{n}</b><span>{m}</span></div><small>{w}</small></div>"
                    for i, (k, n, m, w) in enumerate(CHATS))
    return f"""<h2>{name}</h2><div class=win style="{css}">
<aside><div class="card phone"><div class=screen><span>2:45</span></div><div><b class=title>Galaxy S20 5G</b>
<span class=dim><em></em>Connected · 84%</span></div></div>
<div class=quick><div>◉<span>Ring</span></div><div>▭<span>Screen</span></div><div>♪<span>Media</span></div><div>↥<span>Send</span></div></div>
<div class="card list"><header><b>Notifications</b><small>Clear all</small></header>{notes}</div></aside>
<main><nav><span class=on>Messages</span><span>Photos</span><span>Apps</span><span>Calls</span><u>— ▢ ✕</u></nav>
<div class="card body"><section><header><b class=title>Messages</b><button>＋</button></header><div class=search>Search</div>{chats}</section>
<article><header><i>AR</i><b>Ayesha Rahman</b></header><div class=thread><p>Did you see the venue?</p><p class=me>Yes, looks great.</p>
<p>Are we still on for 5 pm?</p></div><footer><div class=search>Message</div><button>↑</button></footer></article></div></main></div>"""


STYLE = """
*{box-sizing:border-box;margin:0;padding:0}body{font:13px/1.4 Inter,'Adwaita Sans',sans-serif;background:#8e8e93;padding:24px;width:1148px}
h2{color:#fff;margin:0 0 8px;font-size:15px}.win{display:flex;gap:14px;width:1100px;height:690px;padding:14px;border-radius:18px;background:var(--bg);color:var(--text);margin-bottom:28px;box-shadow:0 20px 50px rgba(0,0,0,.25)}
.card{background:var(--card);border:1px solid var(--line);border-radius:16px;box-shadow:0 4px 18px rgba(0,0,0,.05)}
aside{width:280px;display:flex;flex-direction:column;gap:12px}main{flex:1;display:flex;flex-direction:column;gap:12px;min-width:0}
.phone{display:flex;gap:14px;padding:14px;align-items:center}.screen{width:52px;height:96px;border-radius:12px;border:2px solid #222;background:linear-gradient(160deg,#5e8bff,#b46bff 60%,#ff8fa3);color:#fff;font-size:10px;text-align:center;padding-top:8px}
.title{display:block;font-size:17px;letter-spacing:-.02em}.dim,.chat span,.note small,small{color:var(--dim)}em{display:inline-block;width:7px;height:7px;border-radius:9px;background:#30d158;margin-right:6px}
.quick{display:grid;grid-template-columns:repeat(4,1fr);gap:8px}.quick div{background:var(--card);border:1px solid var(--line);border-radius:14px;text-align:center;padding:10px 0;font-size:16px}.quick span{display:block;font-size:11px;color:var(--dim)}
.list{flex:1;padding:8px;overflow:hidden}header{display:flex;justify-content:space-between;align-items:center;padding:6px 8px;gap:10px}
.note{padding:10px;border-radius:12px;background:var(--soft);margin-top:6px}.note small,.note b,.note span{display:block}
nav{display:flex;gap:30px;justify-content:center;align-items:center;height:38px;position:relative;font-weight:500;color:var(--dim)}nav span{padding:7px 2px;border-bottom:2px solid transparent}nav .on{color:var(--text);border-color:var(--accent)}u{position:absolute;right:6px;text-decoration:none;letter-spacing:6px}
.body{flex:1;display:flex;overflow:hidden}section{width:300px;border-right:1px solid var(--line);padding:10px}article{flex:1;display:flex;flex-direction:column;min-width:0}
.search{background:var(--soft);border-radius:10px;padding:8px 12px;color:var(--dim);margin:6px 4px;flex:1}
.chat{display:flex;gap:10px;padding:10px;border-radius:12px;align-items:center}.chat.on{background:var(--soft)}.chat div{flex:1}.chat b,.chat span{display:block}
i{font-style:normal;width:36px;height:36px;border-radius:50%;display:grid;place-items:center;background:var(--soft);font-weight:600;font-size:12px}
article>header{justify-content:flex-start;border-bottom:1px solid var(--line);padding:12px 16px}.thread{flex:1;display:flex;flex-direction:column;justify-content:flex-end;gap:8px;padding:18px}
p{background:var(--soft);padding:9px 14px;border-radius:18px;align-self:flex-start}p.me{background:var(--accent);color:#fff;align-self:flex-end}
footer{display:flex;gap:6px;padding:10px;align-items:center}button{border:0;width:30px;height:30px;border-radius:50%;background:var(--accent);color:#fff;font-size:15px}
"""
out = Path(__file__).with_name("mockups.html")
out.write_text(f"<!doctype html><meta charset=utf-8><title>REA Link mockups</title><style>{STYLE}</style>" + "".join(map(window, THEMES)))
