import json
import os
import re
import time
import urllib.parse
import urllib.request

HERE = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.join(HERE, "slang.json")
API = "https://ru.wiktionary.org/w/api.php"
CATEGORY = "Категория:Молодёжные выражения/ru"
UA = {"User-Agent": "ponb-local-assistant/1.0 (educational, slang dictionary)"}


def api(params):
    params["format"] = "json"
    url = API + "?" + urllib.parse.urlencode(params)
    req = urllib.request.Request(url, headers=UA)
    return json.loads(urllib.request.urlopen(req, timeout=40).read().decode("utf-8"))


def category_titles():
    titles = []
    cont = None
    while True:
        p = {"action": "query", "list": "categorymembers", "cmtitle": CATEGORY,
             "cmlimit": "500", "cmnamespace": "0"}
        if cont:
            p["cmcontinue"] = cont
        r = api(p)
        titles += [m["title"] for m in r["query"]["categorymembers"]]
        cont = r.get("continue", {}).get("cmcontinue")
        if not cont:
            break
    return titles


def clean(text):
    text = re.sub(r"<ref[^>]*>.*?</ref>", "", text, flags=re.S)
    text = re.sub(r"<ref[^>]*/>", "", text)
    text = re.sub(r"\{\{[^{}]*\}\}", "", text)
    text = re.sub(r"\{\{[^{}]*\}\}", "", text)
    text = re.sub(r"\[\[(?:[^|\]]*\|)?([^\]]*)\]\]", r"\1", text)
    text = text.replace("'''", "").replace("''", "")
    text = re.sub(r"<[^>]+>", "", text)
    text = re.sub(r"\s+", " ", text).strip()
    return text


def extract_definition(wikitext):
    lines = wikitext.splitlines()
    for ln in lines:
        if ln.startswith("# ") and not ln.startswith("# :") and not ln.startswith("#: "):
            d = clean(ln[2:])
            if len(d) >= 3:
                return d[:300]
    return None


def fetch_definitions(titles):
    result = {}
    for i in range(0, len(titles), 40):
        batch = titles[i:i + 40]
        p = {"action": "query", "prop": "revisions", "rvprop": "content", "rvslots": "main",
             "titles": "|".join(batch)}
        try:
            r = api(p)
        except Exception as e:
            print("batch error:", e)
            time.sleep(2)
            continue
        pages = r.get("query", {}).get("pages", {})
        for pg in pages.values():
            title = pg.get("title")
            revs = pg.get("revisions")
            if not title or not revs:
                continue
            content = revs[0].get("slots", {}).get("main", {}).get("*", "")
            d = extract_definition(content)
            if d:
                result[title.lower()] = d
        print("progress:", min(i + 40, len(titles)), "/", len(titles), "done:", len(result))
        time.sleep(0.3)
    return result


def main():
    titles = category_titles()
    print("titles in category:", len(titles))
    defs = fetch_definitions(titles)
    print("definitions:", len(defs))
    with open(OUT, "w", encoding="utf-8") as f:
        json.dump(defs, f, ensure_ascii=False, indent=1)
    print("saved:", OUT)


if __name__ == "__main__":
    main()