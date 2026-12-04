"""설정, 비밀값, 경로, JSON 꺼내기 같은 공통 도구"""
import json, os, re, sqlite3, time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]          # 저장소 맨 위
PIPE = ROOT / "pipeline"
MAP = ROOT / "map"                                  # 학문탐색 지도 프로젝트 (build.py가 있는 곳)
OUT = PIPE / "out"
STATE = PIPE / "state"


def load_env():
    """저장소 맨 위의 .env를 읽는다. 키는 코드나 깃에 넣지 않고 .env에만 둔다."""
    p = ROOT / ".env"
    if p.exists():
        for line in p.read_text(encoding="utf-8").splitlines():
            line = line.strip()
            if not line or line.startswith("#") or "=" not in line: continue
            k, v = line.split("=", 1)
            os.environ.setdefault(k.strip(), v.strip().strip('"').strip("'"))


def load_config():
    load_env()
    cfg = json.loads((PIPE / "config.json").read_text(encoding="utf-8"))
    return cfg


def db():
    STATE.mkdir(parents=True, exist_ok=True)
    c = sqlite3.connect(STATE / "state.db", timeout=30)
    c.row_factory = sqlite3.Row
    c.executescript("""
    create table if not exists items (id integer primary key, run text, source text, url text, title text, text text,
        links text, seed text, discipline text, created real);
    create table if not exists proposals (id integer primary key, run text, kind text, payload text, status text,
        reason text, confidence real, votes text, created real);
    create table if not exists spend (id integer primary key, run text, provider text, input_tokens integer,
        cost_krw real, created real);
    create table if not exists goals (name text primary key, depth integer, parent text, parent_ref text,
        status text, created real);
    create table if not exists aliases (name text, alias text, source text, created real, primary key (name, alias));
    create table if not exists alias_done (name text primary key, created real);
    """)
    return c


def now(): return time.time()


def run_id(): return time.strftime("%Y%m%d_%H%M%S")


def extract_json(text):
    """모델 출력에서 첫 JSON 덩어리를 꺼낸다 (코드 블록이나 앞뒤 설명이 붙어 와도)"""
    if text is None: raise ValueError("빈 출력")
    t = text.strip()
    m = re.search(r"```(?:json)?\s*(.*?)```", t, re.S)
    if m: t = m.group(1).strip()
    for opener, closer in (("[", "]"), ("{", "}")):
        i = t.find(opener)
        if i < 0: continue
        depth, instr, esc = 0, False, False
        for j in range(i, len(t)):
            ch = t[j]
            if instr:
                if esc: esc = False
                elif ch == "\\": esc = True
                elif ch == '"': instr = False
                continue
            if ch == '"': instr = True
            elif ch == opener: depth += 1
            elif ch == closer:
                depth -= 1
                if depth == 0:
                    try: return json.loads(t[i:j + 1])
                    except json.JSONDecodeError: break
    raise ValueError("JSON을 찾지 못했다: " + text[:200])


def clean(s):
    """링크 파일 한 줄의 칸을 깨뜨리는 글자를 지운다"""
    return re.sub(r"[|\n\r]", " ", str(s or "")).strip()
