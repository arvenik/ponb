import os
import sys
import json
import re
import time
import base64
import urllib.request
import subprocess

HERE = os.path.dirname(os.path.abspath(__file__))
MODEL_PATH = os.path.join(HERE, "ponb.pt")
SERVER = "http://127.0.0.1:8080"
CODER_SERVER = "http://127.0.0.1:8081"
CODER_MODEL = os.path.join(HERE, "models", "qwen2.5-coder-3b-instruct-q4_k_m.gguf")
SMART_MODEL = os.path.join(HERE, "models", "Qwen3-4B-Instruct-2507-Q4_K_M.gguf")
LLAMA_SERVER = r"C:\Users\User\AceFoxAI\llama\llama-server.exe"
QWEN_MODEL = r"C:\Users\User\AceFoxAI\models\Qwen2.5-3B-Instruct-Q4_K_M.gguf"
APP_SCRIPT = os.path.join(HERE, "ponb_app.py")

MODELS_DIR = os.path.join(HERE, "models")


def _find_llama():
    cands = [
        os.environ.get("PONB_LLAMA_SERVER"),
        os.path.join(HERE, "llama", "llama-server.exe"),
        r"C:\Users\User\AceFoxAI\llama\llama-server.exe",
        os.path.join(os.environ.get("LOCALAPPDATA") or "", "AceFoxAI", "llama", "llama-server.exe"),
        os.path.join(os.path.expanduser("~"), "AceFoxAI", "llama", "llama-server.exe"),
    ]
    for c in cands:
        if c and os.path.exists(c):
            return c
    return os.path.join(HERE, "llama", "llama-server.exe")


LLAMA_SERVER = _find_llama()
if not os.path.exists(QWEN_MODEL):
    QWEN_MODEL = os.path.join(MODELS_DIR, "Qwen2.5-3B-Instruct-Q4_K_M.gguf")

ACTIVE_MODEL_FILE = os.path.join(HERE, "active_model.json")
MODEL_REGISTRY = {
    "qwen3-4b": {
        "display": "Qwen3-4B-Instruct-2507 (Qwen, умная, по умолчанию)",
        "file": SMART_MODEL, "alias": "local", "ctx": 2048, "family": "Qwen",
        "url": "https://huggingface.co/unsloth/Qwen3-4B-Instruct-2507-GGUF/resolve/main/Qwen3-4B-Instruct-2507-Q4_K_M.gguf",
        "size_mb": 2382,
    },
    "qwen2.5-3b": {
        "display": "Qwen2.5-3B-Instruct (старая, лёгкая)",
        "file": QWEN_MODEL, "alias": "local", "ctx": 2048, "family": "Qwen",
        "url": "https://huggingface.co/bartowski/Qwen2.5-3B-Instruct-GGUF/resolve/main/Qwen2.5-3B-Instruct-Q4_K_M.gguf",
        "size_mb": 1800,
    },
    "qwen2.5-coder-3b": {
        "display": "Qwen2.5-Coder-3B-Instruct (кодер)",
        "file": CODER_MODEL, "alias": "coder", "ctx": 2048, "family": "Qwen", "role": "coder",
        "url": "https://huggingface.co/Qwen/Qwen2.5-Coder-3B-Instruct-GGUF/resolve/main/qwen2.5-coder-3b-instruct-q4_k_m.gguf",
        "size_mb": 2007,
    },
    "llama-3.2-1b": {
        "display": "Llama 3.2 1B Instruct (Meta)",
        "file": os.path.join(MODELS_DIR, "Llama-3.2-1B-Instruct-Q4_K_M.gguf"),
        "alias": "local", "ctx": 2048, "family": "Meta Llama",
        "url": "https://huggingface.co/unsloth/Llama-3.2-1B-Instruct-GGUF/resolve/main/Llama-3.2-1B-Instruct-Q4_K_M.gguf",
        "size_mb": 770,
    },
    "gemma-3-1b": {
        "display": "Gemma 3 1B IT (Google)",
        "file": os.path.join(MODELS_DIR, "gemma-3-1b-it-Q4_K_M.gguf"),
        "alias": "local", "ctx": 2048, "family": "Google Gemma",
        "url": "https://huggingface.co/unsloth/gemma-3-1b-it-GGUF/resolve/main/gemma-3-1b-it-Q4_K_M.gguf",
        "size_mb": 769,
    },
}
DEFAULT_GENERAL_MODEL = "qwen3-4b"

CODER_SYSTEM = (
    "Ты ponb Coder - сильный программист и решатель задач. Ты пишешь код на любых языках "
    "(Python, JavaScript, C++, Java, C#, Go, SQL, HTML/CSS, Bash и других). "
    "Решая задачу: 1) кратко пойми условие и ограничения, 2) объясни идею решения по шагам, "
    "3) дай полный рабочий код с обработкой крайних случаев. "
    "Если задача про Python - дай один блок ```python ...``` с готовым решением, которое можно запустить. "
    "Не придумывай несуществующие библиотеки; если что-то неясно - укажи допущение. Отвечай по-русски."
)

CODE_HINTS = (
    "код", "напиш", "реализ", "программ", "скрипт", "функци", "класс", "алгоритм", "ошибк",
    "python", "javascript", "c++", "java", "html", "css", "sql", "bash", "реши задачу",
    "def ", "return", "сортиров", "парс", "regex", "регулярн", "api", "json", "бот", "сайт",
    "верстк", "тест", "дебаг",
)


def looks_like_code(text):
    t = text.lower()
    return any(h in t for h in CODE_HINTS)


def coder_up():
    try:
        req = urllib.request.Request(CODER_SERVER + "/health", method="GET")
        urllib.request.urlopen(req, timeout=2)
        return True
    except Exception:
        return False


def _port_pid(port):
    try:
        out = subprocess.check_output(["netstat", "-ano"], text=True, errors="ignore")
    except Exception:
        return None
    suffix = ":%d" % port
    for line in out.splitlines():
        parts = line.split()
        if len(parts) >= 5 and parts[1].endswith(suffix) and parts[3].upper() == "LISTENING":
            try:
                return int(parts[4])
            except ValueError:
                pass
    return None


def _stop_port(port):
    pid = _port_pid(port)
    if pid:
        subprocess.run(["taskkill", "/PID", str(pid), "/F"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        for _ in range(20):
            time.sleep(0.5)
            if _port_pid(port) is None:
                break
        time.sleep(1.0)


def _wait_url(url, secs=90):
    for _ in range(secs):
        try:
            urllib.request.urlopen(url + "/health", timeout=2)
            return True
        except Exception:
            time.sleep(1)
    return False


def _launch_llama(model_path, port, alias, ctx=2048):
    args = [LLAMA_SERVER, "-m", model_path, "--host", "127.0.0.1", "--port", str(port),
            "-ngl", "99", "-c", str(ctx), "--alias", alias,
            "-fa", "on", "-ctk", "q8_0", "-ctv", "q8_0",
            "--no-warmup", "-np", "1"]
    subprocess.Popen(
        args,
        stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, creationflags=subprocess.CREATE_NO_WINDOW,
    )


def active_general_model():
    try:
        with open(ACTIVE_MODEL_FILE, encoding="utf-8") as f:
            key = json.load(f).get("general")
        if key in MODEL_REGISTRY and os.path.exists(MODEL_REGISTRY[key]["file"]):
            return key
    except Exception:
        pass
    if os.path.exists(MODEL_REGISTRY[DEFAULT_GENERAL_MODEL]["file"]):
        return DEFAULT_GENERAL_MODEL
    return "qwen2.5-3b"


def set_active_general_model(key):
    with open(ACTIVE_MODEL_FILE, "w", encoding="utf-8") as f:
        json.dump({"general": key}, f, ensure_ascii=False)
    _stop_port(8080)


def ensure_model(which):
    if which == "coder":
        url, port, model, alias, ctx = CODER_SERVER, 8081, CODER_MODEL, "coder", 2048
    else:
        key = active_general_model()
        m = MODEL_REGISTRY[key]
        url, port, model, alias, ctx = SERVER, 8080, m["file"], m["alias"], m["ctx"]
    if _wait_url(url, 1):
        return True
    if not os.path.exists(model):
        return False
    other = 8080 if port == 8081 else 8081
    _stop_port(other)
    _launch_llama(model, port, alias, ctx)
    return _wait_url(url, 120)


def ensure_coder():
    return ensure_model("coder")


def ask_general(system, user, max_tokens=600):
    ensure_model("general")
    return ask_qwen(system, user, max_tokens=max_tokens, server=SERVER, model="local")


def extract_code(reply):
    m = re.search(r"```(?:python|py)?[ \t]*\r?\n(.*?)```", reply, flags=re.S)
    if m:
        return m.group(1).strip()
    return None


def check_python_syntax(code):
    try:
        compile(code, "<ponb_solution>", "exec")
        return None
    except SyntaxError as e:
        return "%s (line %s)" % (e.msg, e.lineno)

BANNER = r"""
   ____             ____
  |  _ \ ___  _ __ | __ ) _   _
  | |_) / _ \| '_ \|  _ \| | | |
  |  __/ (_) | |_) | |_) | |_| |
  |_|   \___/| .__/|____/ \__, |
             |_|          |___/
  твой ИИ: кодер + домашний помощник
"""

HELP = """ponb - твой локальный ИИ

КОМАНДЫ:
  ponb                интерактивный ИИ (кодер на любых языках через Qwen)
  ponb tiny "текст"   быстрый кодер на твоей мини-модели
  ponb "запрос"       задать вопрос/попросить код одной строкой
  ponb code "задача"  решить задачу по коду (Qwen2.5-Coder, синтаксис-проверка)
  ponb image "текст"  нарисовать картинку (SD-Turbo)
  ponb video "a" "b"  сгенерировать видео-морфинг между промптами (можно [кадры])
  ponb slang "слово"  значение молодёжного слова (словарь 556 слов)
  ponb slang          показать случайные слова из словаря сленга
  ponb model          показать модели (Qwen / Llama / ...) и выбрать активную
  ponb pull           список моделей, доступных для скачивания (ponb pull <имя>)
  ponb pull <имя>     скачать модель с HuggingFace (с прогрессом и докачкой)
  ponb map "запрос"   найти адрес/место на карте (OSM; ссылки на Яндекс и 2ГИС)
  ponb app            запустить приложение (веб-интерфейс помощника)
  ponb help           эта справка

Примеры:
  ponb "напиши функцию на javascript, которая складывает два числа"
  ponb code "напиши функцию Python, которая проверяет, является ли строка палиндромом"
  ponb tiny "def greet"
  ponb image "a cute robot assistant, digital art"
  ponb video "a robot, digital art" "a robot, oil painting" 24
  ponb slang "кринж"
  ponb app
"""


def server_up():
    try:
        req = urllib.request.Request(SERVER + "/health", method="GET")
        urllib.request.urlopen(req, timeout=2)
        return True
    except Exception:
        return False


def start_server():
    print("[ponb] поднимаю локальную модель Qwen...")
    subprocess.Popen(
        [LLAMA_SERVER, "-m", QWEN_MODEL, "--host", "127.0.0.1", "--port", "8080", "-ngl", "99", "-c", "4096", "--alias", "local"],
        stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, creationflags=subprocess.CREATE_NO_WINDOW,
    )
    import time
    for _ in range(60):
        time.sleep(1)
        if server_up():
            return True
    return False


def _with_notes(system, user):
    try:
        import slang_lib
        note = slang_lib.slang_note(user)
        if note:
            system = system + "\n" + note
    except Exception:
        pass
    try:
        import geo_lib
        gnote = geo_lib.geo_note(user)
        if gnote:
            system = system + "\n" + gnote
    except Exception:
        pass
    return system


def ask_qwen(system, user, max_tokens=400, server=None, model="local"):
    server = server or SERVER
    system = _with_notes(system, user)
    body = json.dumps({
        "model": model,
        "messages": [{"role": "system", "content": system}, {"role": "user", "content": user}],
        "max_tokens": max_tokens,
    }).encode("utf-8")
    req = urllib.request.Request(
        server + "/v1/chat/completions",
        data=body, headers={"Content-Type": "application/json"},
    )
    with urllib.request.urlopen(req, timeout=180) as resp:
        data = json.loads(resp.read().decode("utf-8"))
    return data["choices"][0]["message"]["content"]


def ask_qwen_stream(system, user, max_tokens=400, server=None, model="local"):
    server = server or SERVER
    system = _with_notes(system, user)
    body = json.dumps({
        "model": model,
        "messages": [{"role": "system", "content": system}, {"role": "user", "content": user}],
        "max_tokens": max_tokens, "stream": True,
    }).encode("utf-8")
    req = urllib.request.Request(
        server + "/v1/chat/completions",
        data=body, headers={"Content-Type": "application/json"},
    )
    parts = []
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
                parts.append(delta)
                sys.stdout.write(delta)
                sys.stdout.flush()
    sys.stdout.write("\n")
    sys.stdout.flush()
    return "".join(parts)


def ask_general_stream(system, user, max_tokens=400):
    ensure_model("general")
    return ask_qwen_stream(system, user, max_tokens=max_tokens, server=SERVER, model="local")


def ask_coder_stream(task, max_tokens=1000):
    if ensure_model("coder"):
        return ask_qwen_stream(CODER_SYSTEM, task, max_tokens=max_tokens, server=CODER_SERVER, model="coder")
    return ask_general_stream(CODER_SYSTEM, task, max_tokens=max_tokens)


def ask_coder(task, max_tokens=1200):
    if ensure_model("coder"):
        return ask_qwen(CODER_SYSTEM, task, max_tokens=max_tokens, server=CODER_SERVER, model="coder")
    return ask_general(CODER_SYSTEM, task, max_tokens=max_tokens)


def load_tiny():
    sys.path.insert(0, HERE)
    from model import GPTConfig, MiniGPT
    import torch
    ckpt = torch.load(MODEL_PATH, map_location="cpu", weights_only=False)
    itos = {i: c for i, c in enumerate(ckpt["chars"])}
    stoi = {c: i for i, c in enumerate(ckpt["chars"])}
    model = MiniGPT(GPTConfig(**ckpt["config"]))
    model.load_state_dict(ckpt["model"])
    model.eval()
    dev = "cuda" if torch.cuda.is_available() else "cpu"
    model.to(dev)
    return model, stoi, itos, dev


def gen_tiny(prompt, model, stoi, itos, dev, max_new=300, temperature=0.8):
    ids = [stoi.get(c, 0) for c in prompt] or [0]
    import torch
    x = torch.tensor([ids], dtype=torch.long, device=dev)
    out = model.generate(x, max_new_tokens=max_new, temperature=temperature, top_k=20)
    return "".join(itos[i] for i in out[0].tolist())


def run_tiny(args):
    model, stoi, itos, dev = load_tiny()
    if args:
        print(gen_tiny(" ".join(args), model, stoi, itos, dev))
        return
    print(BANNER)
    print("Miни-кодер (твоя модель). Выход: /exit")
    while True:
        try:
            prompt = input("ponb~tiny> ").strip()
        except EOFError:
            break
        if prompt in ("/exit", ""):
            break
        print(gen_tiny(prompt, model, stoi, itos, dev))


def interactive(system):
    print(BANNER)
    print("Интерактивный режим. /help — команды, /exit — выход.")
    tiny = None
    while True:
        try:
            prompt = input("ponb> ").strip()
        except (EOFError, KeyboardInterrupt):
            break
        if prompt in ("/exit", "/quit", "/q", ""):
            break
        if prompt in ("/help", "/?"):
            print(HELP)
            continue
        if prompt == "/tiny":
            if tiny is None:
                tiny = load_tiny()
            print("режим tiny включён (используй свою модель)")
            print(gen_tiny("def ", *tiny) if tiny else "")
            continue
        if prompt.startswith("/"):
            parts = prompt.split(None, 1)
            cmd = parts[0].lower()
            rest = parts[1].split() if len(parts) > 1 else []
            if cmd == "/model":
                cmd_model(rest); continue
            if cmd == "/code":
                cmd_code(rest); continue
            if cmd == "/map":
                cmd_map(rest); continue
            if cmd == "/slang":
                cmd_slang(rest); continue
            if cmd == "/pull":
                cmd_pull(rest); continue
            if cmd == "/image":
                cmd_image(rest); continue
            if cmd == "/video":
                cmd_video(rest); continue
            print("Неизвестная команда. /help — список.")
            continue
        try:
            if looks_like_code(prompt):
                ask_coder_stream(prompt)
            else:
                ask_general_stream(system, prompt)
        except Exception as e:
            print("[ponb] ошибка:", e)


def cmd_image(args):
    if not args:
        print('Использование: ponb image "описание картинки"')
        return
    prompt = " ".join(args)
    print("[ponb] рисую: " + prompt + " ...")
    import ponb_video
    with ponb_video._lock:
        pipe = ponb_video.get_pipe()
        img = pipe(prompt=prompt, num_inference_steps=3, guidance_scale=0.0).images[0]
    outdir = os.path.join(HERE, "renders")
    os.makedirs(outdir, exist_ok=True)
    out = os.path.join(outdir, "img_%d.png" % int(time.time()))
    img.save(out)
    print("Готово! Картинка:", out)


def cmd_video(args):
    if not args:
        print('Использование: ponb video "начало" "конец" [кадры]')
        return
    prompt_a = args[0]
    prompt_b = args[1] if len(args) > 1 else prompt_a
    frames = 24
    if len(args) > 2:
        try:
            frames = int(args[2])
        except ValueError:
            pass
    frames = max(8, min(48, frames))
    print("[ponb] делаю видео (%d кадров): %s -> %s ..." % (frames, prompt_a, prompt_b))
    import ponb_video
    path, secs = ponb_video.generate_video(prompt_a, prompt_b, frames=frames)
    print("Готово! Видео: %s (%.1f с)" % (path, secs))


def cmd_code(args):
    task = " ".join(args).strip()
    if not task:
        print('Использование: ponb code "задача по программированию"')
        return
    print("[ponb] решаю задачу (Qwen2.5-Coder)...")
    reply = ask_coder(task)
    code = extract_code(reply)
    if code:
        err = check_python_syntax(code)
        if err:
            print("[ponb] синтаксическая ошибка, прошу модель исправить:", err)
            fix = "Код ниже не проходит проверку синтаксиса Python: %s\nИсправь и верни полный блок ```python ...```.\n\n%s" % (err, code)
            reply2 = ask_coder(fix, max_tokens=1200)
            code2 = extract_code(reply2)
            if code2 and not check_python_syntax(code2):
                reply, code = reply2, code2
    print(reply)
    if code and not check_python_syntax(code):
        outdir = os.path.join(HERE, "solutions")
        os.makedirs(outdir, exist_ok=True)
        out = os.path.join(outdir, "solution_%d.py" % int(time.time()))
        with open(out, "w", encoding="utf-8") as f:
            f.write(code + "\n")
        print("\n[ponb] Python-код сохранён:", out)
        print("[ponb] проверить запуск: python \"%s\"" % out)


def cmd_map(args):
    if not args:
        print('Использование: ponb map "адрес или место"')
        return
    import geo_lib
    print(geo_lib.format_text(" ".join(args)))


def cmd_slang(args):
    import slang_lib
    d = slang_lib.load_slang()
    if not args:
        import random
        keys = random.sample(list(d.keys()), min(20, len(d)))
        print("Словарь сленга ponb: %d слов. Примеры:" % len(d))
        for k in keys:
            print("  %s — %s" % (k, d[k]))
        print('\nСпроси значение: ponb slang "кринж"')
        return
    q = " ".join(args).lower().strip()
    if q in d:
        print("%s — %s" % (q, d[q]))
        return
    found = slang_lib.find_slang(q)
    if found:
        for w, desc in found[:10]:
            print("%s — %s" % (w, desc))
    else:
        print("В словаре такого слова нет. Напиши: ponb \"что значит ...\" — модель ответит.")


def cmd_model(args):
    if not args or args[0] in ("list", "ls"):
        act = active_general_model()
        print("Модели ponb (общий чат):")
        for k, m in MODEL_REGISTRY.items():
            if m.get("role") == "coder":
                continue
            mark = "*" if k == act else " "
            ok = "есть" if os.path.exists(m["file"]) else "нет файла"
            print(" %s %s - %s [%s]" % (mark, k, m["display"], ok))
        print("Кодер: %s" % os.path.basename(CODER_MODEL))
        print("\nВыбрать: ponb model <имя>   (например: ponb model llama-3.2-1b)")
        return
    key = args[0]
    if key not in MODEL_REGISTRY or MODEL_REGISTRY[key].get("role") == "coder":
        print("Не знаю такую модель. Доступные:",
              ", ".join(k for k, m in MODEL_REGISTRY.items() if m.get("role") != "coder"))
        return
    if not os.path.exists(MODEL_REGISTRY[key]["file"]):
        print("Файл модели не скачан:", MODEL_REGISTRY[key]["file"])
        return
    set_active_general_model(key)
    print("Активная модель для чата:", key, "-", MODEL_REGISTRY[key]["display"])
    print("Сервер на 8080 остановлен; при следующем запросе поднимется выбранная модель.")


def _download_with_progress(url, dest, label=None):
    dest_dir = os.path.dirname(dest)
    os.makedirs(dest_dir, exist_ok=True)
    tmp = dest + ".part"
    have = os.path.getsize(tmp) if os.path.exists(tmp) else 0
    headers = {"User-Agent": "ponb-cli/1.0"}
    if have:
        headers["Range"] = "bytes=%d-" % have
    req = urllib.request.Request(url, headers=headers)
    with urllib.request.urlopen(req, timeout=60) as r:
        if have and getattr(r, "status", 200) != 206:
            have = 0
        total = int(r.headers.get("Content-Length") or 0) + have
        mode = "ab" if have else "wb"
        done = have
        last = 0.0
        with open(tmp, mode) as f:
            while True:
                chunk = r.read(1024 * 256)
                if not chunk:
                    break
                f.write(chunk)
                done += len(chunk)
                now = time.time()
                if now - last >= 0.5:
                    last = now
                    name = label or os.path.basename(dest)
                    if total:
                        sys.stdout.write("\r  %s: %.1f / %.1f MB (%.0f%%)" % (
                            name, done / 1048576.0, total / 1048576.0, done * 100.0 / total))
                    else:
                        sys.stdout.write("\r  %s: %.1f MB" % (name, done / 1048576.0))
                    sys.stdout.flush()
    sys.stdout.write("\n")
    if os.path.exists(dest):
        os.remove(dest)
    os.replace(tmp, dest)
    return os.path.getsize(dest)


def cmd_pull(args):
    if not args or args[0] in ("list", "ls"):
        print("Модели ponb для скачивания (ponb pull <имя>):")
        for k, m in MODEL_REGISTRY.items():
            if not m.get("url"):
                continue
            state = "скачана" if os.path.exists(m["file"]) else "не скачана (~%s МБ)" % m.get("size_mb", "?")
            print("  %-18s %-42s %s" % (k, m["display"], state))
        print("\nПример: ponb pull gemma-3-1b")
        return
    key = args[0]
    if key not in MODEL_REGISTRY:
        print("Не знаю такую модель. Доступные: " + ", ".join(MODEL_REGISTRY.keys()))
        return
    m = MODEL_REGISTRY[key]
    if os.path.exists(m["file"]) and os.path.getsize(m["file"]) > 100_000_000:
        print("Модель уже скачана:", m["file"])
        return
    url = m.get("url")
    if not url:
        print("У этой модели нет ссылки для скачивания.")
        return
    print("[ponb] качаю %s (~%s МБ)..." % (m["display"], m.get("size_mb", "?")))
    try:
        size = _download_with_progress(url, m["file"], label=key)
        print("Готово: %s (%.1f МБ)" % (m["file"], size / 1048576.0))
    except Exception as e:
        print("Ошибка скачивания:", e)


def main():
    args = sys.argv[1:]
    if args and args[0] in ("help", "--help", "-h", "-?"):
        print(HELP)
        return
    if args and args[0] == "app":
        subprocess.run([sys.executable, APP_SCRIPT])
        return
    if args and args[0] == "tiny":
        run_tiny(args[1:])
        return
    if args and args[0] == "image":
        cmd_image(args[1:])
        return
    if args and args[0] == "video":
        cmd_video(args[1:])
        return
    if args and args[0] == "slang":
        cmd_slang(args[1:])
        return
    if args and args[0] == "code":
        cmd_code(args[1:])
        return
    if args and args[0] == "model":
        cmd_model(args[1:])
        return
    if args and args[0] in ("pull", "install", "download"):
        cmd_pull(args[1:])
        return
    if args and args[0] == "map":
        cmd_map(args[1:])
        return
    if not os.path.exists(QWEN_MODEL) and not os.path.exists(CODER_MODEL):
        print("[ponb] модели не найдены. Использую мини-кодер.")
        run_tiny([])
        return
    if args:
        text = " ".join(args)
        if looks_like_code(text):
            ask_coder_stream(text)
        else:
            ask_general_stream(
                "Ты ponb - очень умный локальный ИИ-помощник. Отвечай точно и по делу. Если задача требует размышления - продумай шаги и перепроверь результат; в ответе покажи ход решения, когда это полезно, затем дай ясный итоговый ответ. Не выдумывай факты: если не уверен - честно скажи. Понимаешь современный молодёжный сленг и уместно его используешь. Отвечай по-русски.",
                text)
    else:
        interactive("Ты ponb - очень умный локальный ИИ-помощник. Отвечай точно и по делу. Если задача требует размышления - продумай шаги и перепроверь результат; в ответе покажи ход решения, когда это полезно, затем дай ясный итоговый ответ. Не выдумывай факты: если не уверен - честно скажи. Понимаешь современный молодёжный сленг и уместно его используешь. Отвечай по-русски.")


if __name__ == "__main__":
    main()