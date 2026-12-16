import io
import json
import os
import sys
import time
import urllib.request
import webbrowser
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

try:
    import torch
    from diffusers import AutoPipelineForText2Image
    _HAS_IMG = True
except Exception:
    _HAS_IMG = False

HERE = os.path.dirname(os.path.abspath(__file__))
SERVER = "http://127.0.0.1:8080"
CODER_SERVER = "http://127.0.0.1:8081"
CODER_MODEL = os.path.join(HERE, "models", "qwen2.5-coder-3b-instruct-q4_k_m.gguf")
LLAMA_EXE = r"C:\Users\User\AceFoxAI\llama\llama-server.exe"
PORT = 8123
_coder_lock = threading.Lock()


def _ensure_model(which):
    try:
        import ponb
        with _coder_lock:
            return ponb.ensure_model(which)
    except Exception:
        return False

PAGE = r"""<!DOCTYPE html>
<html lang="ru">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>ponb — домашний ИИ</title>
<style>
  :root { --bg:#0f1117; --panel:#181b25; --accent:#7c6cff; --ok:#3ddc84; }
  * { box-sizing:border-box; }
  body { margin:0; font-family:system-ui,Segoe UI,sans-serif; background:var(--bg); color:#e8eaf1; height:100vh; display:flex; flex-direction:column; }
  header { padding:14px 20px; background:var(--panel); border-bottom:1px solid #262a38; display:flex; align-items:center; gap:12px; }
  header .logo { font-size:20px; font-weight:800; color:var(--accent); }
  header .sub { color:#8b90a0; font-size:13px; }
  .layout { flex:1; display:flex; overflow:hidden; }
  .chats { width:220px; background:var(--panel); border-right:1px solid #262a38; padding:12px; overflow:auto; }
  .chats .new { width:100%; padding:10px; border:none; border-radius:8px; background:var(--accent); color:#fff; font-weight:700; cursor:pointer; }
  .chat-item { padding:9px; border-radius:7px; cursor:pointer; color:#c6cadd; margin-top:6px; }
  .chat-item:hover, .chat-item.active { background:#232838; }
  main { flex:1; display:flex; flex-direction:column; }
  #log { flex:1; overflow:auto; padding:18px; display:flex; flex-direction:column; gap:12px; }
  .msg { max-width:75%; padding:10px 14px; border-radius:12px; white-space:pre-wrap; line-height:1.45; }
  .user { align-self:flex-end; background:var(--accent); }
  .bot { align-self:flex-start; background:var(--panel); border:1px solid #2a2f40; }
  .bot pre { background:#0c0e15; padding:10px; border-radius:8px; overflow:auto; }
  .bot code { font-family:Consolas,monospace; }
  .row { display:flex; gap:8px; padding:12px; border-top:1px solid #262a38; background:var(--panel); }
  #inp { flex:1; resize:none; border:1px solid #2a2f40; border-radius:10px; background:#0c0e15; color:#e8eaf1; padding:12px; font-family:inherit; }
  #send { padding:0 20px; border:none; border-radius:10px; background:var(--accent); color:#fff; font-weight:700; cursor:pointer; }
  .busy { opacity:.5; pointer-events:none; }
  .tools { display:flex; gap:8px; padding:10px 16px; background:var(--panel); border-top:1px solid #262a38; }
  .tool { padding:8px 14px; border-radius:8px; border:1px solid #2a2f40; background:#0c0e15; color:#c6cadd; cursor:pointer; }
  .tool:disabled { opacity:.4; cursor:not-allowed; }
  .tmpl { font-size:12px; color:#6f7588; }
</style>
</head>
<body>
<header>
  <div class="logo">ponb</div>
  <div class="sub">домашний ИИ: код на разных языках, помощь по дому и учёбе</div>
  <div style="flex:1"></div>
  <div id="status" style="font-size:12px;color:#8b90a0">~</div>
</header>
<div class="layout">
  <div class="chats">
    <button class="new" onclick="newChat()">+ Новый чат</button>
    <div id="chatList"></div>
  </div>
  <main>
    <div class="tools">
      <button class="tool" id="coder" onclick="setMode('coder')">👨‍💻 Кодер</button>
      <button class="tool" id="home" onclick="setMode('home')">🏠 Помощь</button>
      <button class="tool" id="study" onclick="setMode('study')">📚 Учёба</button>
      <button class="tool" id="slang" onclick="setMode('slang')">😎 Сленг</button>
      <button class="tool" id="img" onclick="openImg()">🖼 Картинка</button>
      <button class="tool" id="vid" onclick="openVid()">🎬 Видео</button>
      <span style="flex:1"></span>
      <span class="tmpl" id="tip"></span>
    </div>
    <div id="log"></div>
    <div class="row">
      <textarea id="inp" rows="1" placeholder="Спроси ponb о чём-нибудь или попроси написать код..."></textarea>
      <button id="send" onclick="send()">➤</button>
    </div>
  </main>
</div>
<script>
const modes = {
  coder:["Ты ponb - ИИ-кодер. Пишешь код на любых языках (Python, JavaScript, C++, HTML/CSS...). Показывай код с подсветкой в блоках ```. Кратко объясняй.","Кодер","Пример: напиши сортировку на C++"],
  home:["Ты ponb - домашний ИИ-помощник. Помогаешь по дому, с бытовыми вопросами, отвечаешь по-русски лаконично и по делу.","Помощь","Пример: как убрать пятно от кофе"],
  study:["Ты ponb - репетитор. Объясняешь понятно, с примерами, по шагам. Отвечаешь по-русски.","Учёба","Пример: объясни теорему Пифагора"],
  slang:["Ты ponb - свой в доску молодёжный ИИ. Понимаешь и живо используешь современный молодёжный сленг (кринж, вайб, рофл, имба, краш, топчик, база, скуф и т.п.). Отвечай по-русски, в меру с юмором, не переигрывай.","Сленг","Пример: что такое кринж?"]
};
let mode="coder", chats={}, active=null, seq=0;
function el(id){return document.getElementById(id);}
function esc(s){return s.replace(/&/g,"&amp;").replace(/</g,"&lt;").replace(/>/g,"&gt;");}
function md(t){
  let out="", i=0;
  while(i<t.length){
    if(t.startsWith("```",i)){
      if(i>0){out+=esc(t.slice(0,i));t=t.slice(i);i=0;}
      let e=t.indexOf("```",3);
      if(e<0){out+="<pre>"+esc(t.substring(3))+"</pre>";break;}
      out+="<pre>"+esc(t.substring(3,e))+"</pre>"; t=t.slice(e+3); i=0;
    } else {i++;}
  }
  if(t) out+=esc(t);
  return out;
}
function setMode(m){mode=m;document.querySelectorAll(".tool").forEach(b=>b.style.background="");el(m).style.background="#2a2f40";el("tip").textContent=modes[m][2];}
function newChat(){if(!chats[active]||chats[active].length){seq++;chats[seq]=[];active=seq;renderChats();renderLog();}}
function renderChats(){el("chatList").innerHTML=Object.keys(chats).map(k=>`<div class="chat-item ${k==active?"active":""}" onclick="openChat(${k})">Чат #${k}</div>`).join("");}
function openChat(k){active=k;renderChats();renderLog();}
function addMsg(role,text,isThink){
  if(!chats[active]){seq++;active=seq;}
  if(!chats[active]) chats[active]=[];
  chats[active].push({role,text});
  renderLog();
}
function renderLog(){
  if(!active){el("log").innerHTML="<div style='color:#6f7588;padding:20px'>Выбери или создай чат, затем напиши сообщение.</div>";return;}
  el("log").innerHTML=chats[active].map(m=>m.img
    ? `<div class="msg ${m.role}"><img src="${m.img}" style="max-width:280px;border-radius:10px"></div>`
    : m.video
    ? `<div class="msg ${m.role}"><video src="${m.video}" controls autoplay loop muted style="max-width:320px;border-radius:10px"></video></div>`
    : `<div class="msg ${m.role}">${md(m.text)}</div>`).join("");
  el("log").scrollTop=el("log").scrollHeight;
}
function setBusy(b){el("inp").disabled=b;el("send").disabled=b;el("send").textContent=b?"…":"➤";el("status").textContent=b?"думаю…":"~";}
async function send(){
  const inp=el("inp");const text=inp.value.trim();if(!text)return;inp.value="";
  addMsg("user",text);setBusy(true);inp.style.height="auto";
  if(!chats[active]) chats[active]=[];
  const msg={role:"bot",text:""}; chats[active].push(msg); renderLog();
  let acc="";
  try{
    const r=await fetch("/api/chat",{method:"POST",headers:{"Content-Type":"application/json"},body:JSON.stringify({mode,message:text,history:(chats[active]||[]).slice(0,-2),stream:true})});
    if(!r.ok || !r.body) throw new Error("HTTP "+r.status);
    const reader=r.body.getReader(); const dec=new TextDecoder(); let buf="";
    while(true){
      const {done,value}=await reader.read();
      if(done) break;
      buf+=dec.decode(value,{stream:true});
      let idx;
      while((idx=buf.indexOf("\n\n"))>=0){
        const part=buf.slice(0,idx); buf=buf.slice(idx+2);
        for(const line of part.split("\n")){
          if(!line.startsWith("data:")) continue;
          const payload=line.slice(5).trim();
          if(payload==="[DONE]") continue;
          try{
            const obj=JSON.parse(payload);
            if(obj.delta){ acc+=obj.delta; msg.text=acc; renderLog(); }
            if(obj.error){ msg.text=acc||("Ошибка: "+obj.error); renderLog(); }
          }catch(e){}
        }
      }
    }
    if(!msg.text) msg.text="(пустой ответ)";
  }catch(e){
    try{
      const r=await fetch("/api/chat",{method:"POST",headers:{"Content-Type":"application/json"},body:JSON.stringify({mode,message:text,history:(chats[active]||[]).slice(0,-2)})});
      const d=await r.json(); msg.text=d.reply||"";
    }catch(e2){ msg.text="Ошибка связи: "+e2; }
    renderLog();
  }
  setBusy(false);
}
function genImage(){el("status").textContent="генерация картинок ещё не подключена";}
function openImg(){
  const p=prompt("Что нарисовать? (на английском лучше)","a cute robot assistant, digital art");
  if(!p)return;
  if(!active||!chats[active])newChat();
  addMsg("user","🖼 Нарисуй: "+p);
  setBusy(true);el("status").textContent="рисую…";
  fetch("/api/image",{method:"POST",headers:{"Content-Type":"application/json"},body:JSON.stringify({prompt:p})})
    .then(r=>{if(!r.ok)throw new Error("ошибка генерации");return r.blob();})
    .then(b=>{
      const url=URL.createObjectURL(b);
      chats[active].push({role:"bot",text:"",img:url});renderLog();setBusy(false);el("status").textContent="~";
    }).catch(e=>{addMsg("bot","Не удалось нарисовать: "+e.message);setBusy(false);el("status").textContent="~";});
}
function genVideo(){el("status").textContent="генерация видео не поддерживается на этом ПК";}
function openVid(){
  const a=prompt("С чего начать? (английский промпт)","a cute robot assistant, digital art");
  if(!a)return;
  const b=prompt("Чем закончить? (можно оставить как есть)","a cute robot assistant, watercolor painting");
  if(!b)return;
  if(!active||!chats[active])newChat();
  addMsg("user","🎬 Видео: "+a+" → "+b);
  setBusy(true);el("status").textContent="рисую кадры…";
  fetch("/api/video",{method:"POST",headers:{"Content-Type":"application/json"},body:JSON.stringify({prompt:a,prompt2:b,frames:24})})
    .then(r=>{if(!r.ok)throw new Error("ошибка генерации видео");return r.blob();})
    .then(bl=>{
      const url=URL.createObjectURL(bl);
      chats[active].push({role:"bot",text:"",video:url});renderLog();setBusy(false);el("status").textContent="~";
    }).catch(e=>{addMsg("bot","Не удалось сделать видео: "+e.message);setBusy(false);el("status").textContent="~";});
}
el("inp").addEventListener("keydown",e=>{if(e.key=="Enter"&&!e.shiftKey){e.preventDefault();send();}});
setMode("coder");newChat();
</script>
</body>
</html>
"""


_pipe = None
_pipe_lock = threading.Lock()
IMG_MODEL_DIR = os.path.join(HERE, "sd_turbo")


def _get_pipe():
    if not _HAS_IMG:
        raise RuntimeError("diffusers не установлен")
    import ponb_video
    return ponb_video.get_pipe()


def _release_img():
    try:
        import ponb_video
        ponb_video.release_pipe()
    except Exception:
        pass


def _gen_image(prompt):
    import ponb_video
    with ponb_video._lock:
        pipe = _get_pipe()
        out = pipe(prompt=prompt, num_inference_steps=3, guidance_scale=0.0).images[0]
    buf = io.BytesIO()
    out.save(buf, format="PNG")
    return buf.getvalue()


class Handler(BaseHTTPRequestHandler):
    def log_message(self, *a):
        pass

    def _send(self, code, obj, ctype="application/json"):
        body = json.dumps(obj, ensure_ascii=False).encode("utf-8") if not isinstance(obj, bytes) else obj
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        if self.path in ("/", "/index.html"):
            body = PAGE.encode("utf-8")
            self.send_response(200)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)
        else:
            self._send(404, {"error": "not found"})

    def do_POST(self):
        if self.path == "/api/chat":
            n = int(self.headers.get("Content-Length", 0))
            data = json.loads(self.rfile.read(n).decode("utf-8"))
            modes_map = {
                "coder": "Ты ponb Coder - сильный программист и решатель задач. Пишешь код на любых языках (Python, JavaScript, C++, Java, C#, Go, SQL, HTML/CSS, Bash...). Решая задачу: 1) кратко пойми условие и ограничения, 2) объясни идею по шагам, 3) дай полный рабочий код с примерами и крайними случаями. Код в блоках ``` с указанием языка. Не придумывай несуществующие библиотеки.",
                "home": "Ты ponb - умный домашний ИИ-помощник. Рассуждай по шагам перед ответом. Практичные короткие советы по-русски. Если просят посчитать - сделай расчёт точно, по шагам.",
                "study": "Ты ponb - умный репетитор. Объясняешь по шагам, с примерами, проверяешь промежуточные выкладки. Отвечаешь по-русски. Сначала приведи ход решения, потом ответ.",
                "slang": "Ты ponb - свой в доску молодёжный ИИ. Понимаешь и живо используешь современный молодёжный сленг (кринж, вайб, рофл, имба, краш, топчик, база, скуф и т.п.). Отвечай по-русски, в меру с юмором, не переигрывай.",
            }
            mode = data.get("mode", "coder")
            smart = "Ты ponb - очень умный ИИ-помощник. Отвечай точно и по делу. Если задача требует размышления - продумай шаги и перепроверь результат; покажи ход решения, когда это полезно, затем дай ясный итоговый ответ. Не выдумывай факты: если не уверен - честно скажи. Знаешь современный молодёжный сленг и уместно его используешь."
            system = smart + " " + modes_map.get(mode, modes_map["coder"])
            try:
                import slang_lib
                note = slang_lib.slang_note(data.get("message", ""))
                if note:
                    system = system + "\n" + note
            except Exception:
                pass
            try:
                import geo_lib
                gnote = geo_lib.geo_note(data.get("message", ""))
                if gnote:
                    system = system + "\n" + gnote
            except Exception:
                pass
            messages = [{"role": "system", "content": system}]
            for m in (data.get("history") or [])[-20:]:
                messages.append({"role": m["role"], "content": m["text"]})
            messages.append({"role": "user", "content": data.get("message", "")})
            use_coder = (mode == "coder") and _ensure_model("coder")
            if use_coder:
                server_send = CODER_SERVER
                model_name = "coder"
                max_tokens = 1000
            else:
                _ensure_model("general")
                server_send = SERVER
                model_name = "local"
                max_tokens = 500
            use_stream = bool(data.get("stream"))
            payload = {"model": model_name, "messages": messages, "max_tokens": max_tokens}
            if use_stream:
                payload["stream"] = True
                body = json.dumps(payload).encode("utf-8")
                req = urllib.request.Request(server_send + "/v1/chat/completions", data=body, headers={"Content-Type": "application/json"})
                self.send_response(200)
                self.send_header("Content-Type", "text/event-stream; charset=utf-8")
                self.send_header("Cache-Control", "no-cache")
                self.end_headers()
                try:
                    with urllib.request.urlopen(req, timeout=300) as resp:
                        for raw in resp:
                            line = raw.decode("utf-8", "ignore").strip()
                            if not line.startswith("data:"):
                                continue
                            pl = line[5:].strip()
                            if pl == "[DONE]":
                                break
                            try:
                                obj = json.loads(pl)
                            except Exception:
                                continue
                            delta = (obj.get("choices") or [{}])[0].get("delta", {}).get("content") or ""
                            if delta:
                                self.wfile.write(("data: " + json.dumps({"delta": delta}, ensure_ascii=False) + "\n\n").encode("utf-8"))
                                self.wfile.flush()
                except Exception as e:
                    self.wfile.write(("data: " + json.dumps({"error": str(e)}, ensure_ascii=False) + "\n\n").encode("utf-8"))
                    self.wfile.flush()
                try:
                    self.wfile.write(b"data: [DONE]\n\n")
                    self.wfile.flush()
                except Exception:
                    pass
                return
            body = json.dumps(payload).encode("utf-8")
            req = urllib.request.Request(server_send + "/v1/chat/completions", data=body, headers={"Content-Type": "application/json"})
            try:
                with urllib.request.urlopen(req, timeout=300) as resp:
                    d = json.loads(resp.read().decode("utf-8"))
                reply = d["choices"][0]["message"]["content"]
            except Exception as e:
                reply = "Ошибка локальной модели: " + str(e)
            self._send(200, {"reply": reply})
        elif self.path == "/api/image":
            n = int(self.headers.get("Content-Length", 0))
            data = json.loads(self.rfile.read(n).decode("utf-8"))
            prompt = data.get("prompt", "a beautiful landscape")
            try:
                png = _gen_image(prompt)
                self.send_response(200)
                self.send_header("Content-Type", "image/png")
                self.send_header("Content-Length", str(len(png)))
                self.end_headers()
                self.wfile.write(png)
                _release_img()
            except Exception as e:
                _release_img()
                self._send(500, {"error": str(e)})
        elif self.path == "/api/video":
            n = int(self.headers.get("Content-Length", 0))
            data = json.loads(self.rfile.read(n).decode("utf-8"))
            prompt = data.get("prompt", "a beautiful landscape")
            prompt2 = data.get("prompt2") or prompt
            frames = int(data.get("frames", 24))
            frames = max(8, min(48, frames))
            try:
                import ponb_video
                path, _ = ponb_video.generate_video(prompt, prompt2, frames=frames)
                with open(path, "rb") as f:
                    mp4 = f.read()
                self._send(200, mp4, ctype="video/mp4")
                _release_img()
            except Exception as e:
                _release_img()
                self._send(500, {"error": str(e)})
        else:
            self._send(404, {"error": "not found"})


def main():
    print("ponb app открывается в браузере: http://127.0.0.1:%d" % PORT)
    webbrowser.open("http://127.0.0.1:%d" % PORT)
    ThreadingHTTPServer(("127.0.0.1", PORT), Handler).serve_forever()


if __name__ == "__main__":
    main()