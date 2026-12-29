"""HTML кабинета и веб-админки: общий каркас с боковым меню."""
import html

from aiohttp import web

e = lambda value: html.escape(str(value))

CSS = """
:root{--bg:#0d0b2e;--card:#ffffff0f;--line:#ffffff22;--ink:#eeeaff;--dim:#b9b4dd;--amber:#ffb547;--violet:#7f6bff;--ok:#4ade80;--bad:#ff7a8a}
*{box-sizing:border-box}
body{margin:0;min-height:100vh;background:radial-gradient(circle at 15% 0,#2b1f78 0,var(--bg) 55%) fixed;color:var(--ink);font:15px/1.55 Onest,system-ui,sans-serif}
.shell{display:grid;grid-template-columns:230px 1fr;gap:24px;max-width:1180px;margin:auto;padding:24px}
aside{position:sticky;top:24px;align-self:start;background:var(--card);border:1px solid var(--line);border-radius:22px;padding:18px}
.brand{font:800 20px Unbounded,system-ui;margin-bottom:4px}.who{color:var(--dim);font-size:13px;word-break:break-all;margin-bottom:14px}
nav a,nav button{display:block;width:100%;text-align:left;text-decoration:none;color:var(--ink);padding:11px 14px;border-radius:12px;margin:3px 0;background:none;border:0;font:inherit;cursor:pointer}
nav a:hover,nav button:hover{background:#ffffff14}nav a.on{background:var(--amber);color:#0d0b2e;font-weight:600}
main{min-width:0}h1{font:800 26px Unbounded,system-ui;margin:6px 0 18px}h2{font-size:17px;margin:0 0 12px}
.card{background:var(--card);border:1px solid var(--line);border-radius:20px;padding:20px;margin-bottom:16px}
.tiles{display:grid;grid-template-columns:repeat(auto-fit,minmax(170px,1fr));gap:14px;margin-bottom:16px}
.tile{background:var(--card);border:1px solid var(--line);border-radius:18px;padding:16px}.tile b{display:block;font-size:24px}.tile span{color:var(--dim);font-size:13px}
.ok{color:var(--ok)}.bad{color:var(--bad)}.dim{color:var(--dim)}
input,select,.btn,button.btn{font:inherit;border-radius:12px;padding:10px 14px;border:1px solid var(--line)}
input,select{background:#0006;color:var(--ink);max-width:100%}option{color:#000}
.btn{display:inline-block;background:var(--amber);color:#0d0b2e;font-weight:600;border:0;cursor:pointer;text-decoration:none}
.btn.ghost{background:#ffffff14;color:var(--ink)}.btn.small{padding:5px 10px;font-size:13px}
form.inline{display:inline-block;margin:2px}form.row{display:flex;flex-wrap:wrap;gap:10px}
code{display:block;background:#0007;border-radius:12px;padding:14px;word-break:break-all}
.scroll{overflow-x:auto}table{width:100%;border-collapse:collapse;font-size:14px}
th,td{text-align:left;padding:9px 10px;border-bottom:1px solid var(--line);vertical-align:top}th{color:var(--dim);font-weight:500;white-space:nowrap}
.chart{display:flex;align-items:flex-end;gap:5px;height:160px}.chart div{flex:1;display:flex;flex-direction:column;justify-content:flex-end;align-items:center;height:100%;font-size:10px;color:var(--dim)}
.chart i{display:block;width:100%;background:linear-gradient(var(--amber),var(--violet));border-radius:5px 5px 0 0;min-height:2px}
.note{border-left:3px solid var(--amber)}li{margin:6px 0}a{color:var(--amber)}
@media(max-width:760px){.shell{grid-template-columns:1fr;padding:12px}aside{position:static}nav{display:flex;flex-wrap:wrap;gap:4px}nav a,nav button{width:auto;margin:0;padding:8px 11px}}
"""


def response(title: str, inner: str, status: int = 200):
    return web.Response(status=status, content_type="text/html", headers={"Cache-Control": "no-store"}, text=(
        "<!doctype html><html lang=ru><meta charset=utf-8>"
        "<meta name=viewport content='width=device-width,initial-scale=1'>"
        "<link rel=stylesheet href='https://fonts.googleapis.com/css2?family=Onest:wght@400;600&family=Unbounded:wght@800&display=swap'>"
        f"<title>{e(title)} — Butovsky</title><style>{CSS}</style>{inner}"))


def layout(title, path, tabs, active, who, logout, body, notice=""):
    links = "".join(f"<a class='{'on' if k == active else ''}' href='{path}?tab={k}'>{label}</a>"
                    for k, label in tabs)
    note = f"<div class='card note' role=status>{e(notice)}</div>" if notice else ""
    return response(title, (
        f"<div class=shell><aside><div class=brand>Butovsky</div><div class=who>{e(who)}</div>"
        f"<nav>{links}<form method=post action='{logout}'><button>🚪 Выйти</button></form></nav></aside>"
        f"<main><h1>{e(title)}</h1>{note}{body}</main></div>"))


def tiles(items):
    return "<div class=tiles>" + "".join(
        f"<div class=tile><b>{value}</b><span>{label}</span></div>" for label, value in items) + "</div>"


def table(head, rows, empty="Пока пусто."):
    if not rows:
        return f"<p class=dim>{empty}</p>"
    return ("<div class=scroll><table><tr>" + "".join(f"<th>{h}</th>" for h in head) + "</tr>"
            + "".join("<tr>" + "".join(f"<td>{c}</td>" for c in r) + "</tr>" for r in rows) + "</table></div>")


def post(action, label, fields=(), style="btn small ghost"):
    hidden = "".join(f"<input type=hidden name='{k}' value='{e(v)}'>" for k, v in fields)
    return f"<form class=inline method=post action='{action}'>{hidden}<button class='{style}'>{label}</button></form>"
