"""n8n이 부르는 작은 HTTP 서버. 표준 라이브러리만 쓴다 (pip 설치 없음).
내 PC에서 직접 돌린다: CLI(claude·codex·gemini)가 내 계정으로 로그인된 곳이어야 카운실이 돈다.
    python -m pipeline.worker.server        (저장소 맨 위에서)
n8n(도커)은 http://host.docker.internal:8787 로 부른다."""
import json, os, sqlite3, subprocess, traceback, urllib.robotparser, urllib.parse
from http.server import ThreadingHTTPServer, BaseHTTPRequestHandler
from .common import load_config, run_id, MAP, ROOT, db
from .catalog import Catalog, build_map
from . import pipeline as P
from .check import check_run
from .council import run_council
from .decide import Budget

CFG = load_config()
_robots = {}


def robots_ok(url):
    """robots.txt가 막는 주소는 모으지 않는다"""
    u = urllib.parse.urlparse(url)
    base = f"{u.scheme}://{u.netloc}"
    if base not in _robots:
        rp = urllib.robotparser.RobotFileParser(base + "/robots.txt")
        try: rp.read()
        except Exception: rp = None
        _robots[base] = rp
    rp = _robots[base]
    return True if rp is None else rp.can_fetch(CFG["crawl"]["user_agent"], url)


def publish():
    """빌드 결과를 Supabase에 넣는다. schema.sql이 표를 지우고 다시 만들기 때문에 기본은 꺼져 있다"""
    if not CFG["publish"]["enabled"]: return dict(skipped="config.json의 publish.enabled가 false라 DB에 넣지 않았다. 사이트용 파일(map/index.html, seed.sql)은 만들어졌다.")
    url = os.environ.get("SUPABASE_DB_URL")
    if not url: return dict(error=".env에 SUPABASE_DB_URL이 없다")
    out = []
    for f in ("schema.sql", "seed.sql"):
        r = subprocess.run(["psql", url, "-v", "ON_ERROR_STOP=1", "-q", "-f", str(MAP / f)], capture_output=True, text=True)
        out.append(dict(file=f, ok=r.returncode == 0, err=r.stderr[-500:]))
        if r.returncode: break
    return dict(results=out)


def plan(q):
    """n8n이 가져갈 수집 목록. robots.txt가 막는 페이지는 여기서 뺀다.
    위키백과는 공식 API(api.php)를 쓰므로 robots 대상이 아니다 (위키미디어 API 이용 규칙: User-Agent를 밝힌다)."""
    import sys as _s
    C = _s.modules["pipeline.worker.catalog"].Catalog()
    only = [x for x in (q.get("only") or "").split(",") if x] or CFG["targets"].get("only")
    since = CFG["targets"].get("retry_before", "")   # 이 실행 번호 이전에 해 본 씨앗은 수집 방식이 달랐으니 다시 해 본다
    with db() as c:
        tried = [r[0] for r in c.execute("select distinct seed from items where seed is not null and (run >= ? or length(text) < 80)", (since,))]
    seeds = C.targets(int(q.get("limit", CFG["targets"]["limit"])), int(q.get("per", CFG["targets"]["per_discipline"])), only, tried)
    lang = CFG["crawl"]["wikipedia"]["lang"]
    fetch = []
    for sd in seeds:
        url = (f"https://{lang}.wikipedia.org/w/api.php?" + urllib.parse.urlencode(dict(
            action="query", format="json", prop="extracts|links", explaintext=1, exsectionformat="plain", redirects=1,
            pllimit="max", plnamespace=0, titles=sd["name"])))
        fetch.append(dict(source="wikipedia", url=url, page=f"https://{lang}.wikipedia.org/wiki/" + urllib.parse.quote(sd["name"]),
                          seed=sd["name"], discipline=sd["discipline"]))
    for en in CFG["crawl"]["sep"].get("entries", []):
        url = f"https://plato.stanford.edu/entries/{en['slug']}/"
        if robots_ok(url): fetch.append(dict(source="sep", url=url, page=url, seed=en.get("seed"), discipline=en.get("discipline", "철학")))
    for en in CFG["crawl"]["snu"].get("urls", []):
        en = en if isinstance(en, dict) else dict(url=en)
        if robots_ok(en["url"]): fetch.append(dict(source="snu", url=en["url"], page=en["url"], seed=en.get("seed"), discipline=en.get("discipline")))
    return dict(run=q.get("run") or run_id(), seeds=seeds, fetch=fetch, user_agent=CFG["crawl"]["user_agent"],
                delay_s=CFG["crawl"]["delay_ms"] / 1000)


ROUTES_GET = {
    "/health": lambda q: dict(ok=True, run=run_id()),
    "/targets": lambda q: plan(q),
    "/robots": lambda q: dict(url=q["url"], allowed=robots_ok(q["url"])),
    "/budget": lambda q: dict(spent_krw=round(Budget(CFG, "-").spent(), 2), cap_krw=CFG["jev"]["budget_krw"]),
}
def reload_code():
    global CFG, P
    import importlib, sys as _s
    for name in ("common", "catalog", "decide", "propose", "check", "council", "pipeline"):
        m = _s.modules.get(f"pipeline.worker.{name}")
        if m: importlib.reload(m)
    from . import pipeline as _P
    P = _P
    CFG = _s.modules["pipeline.worker.common"].load_config()


ROUTES_POST = {
    "/ingest": lambda b: P.ingest(b["run"], b["items"]),
    "/propose": lambda b: P.propose(CFG, b["run"]),
    "/check": lambda b: P.check_run(b["run"]),
    "/council": lambda b: P.run_council(CFG, b["run"]),
    "/finalize": lambda b: P.finalize(CFG, b["run"]),
    "/report": lambda b: P.report(CFG, b["run"]),
    "/publish": lambda b: publish(),
    "/run": lambda b: P.full(CFG, b["run"], b.get("items")),
}


class H(BaseHTTPRequestHandler):
    def _send(self, code, obj):
        data = json.dumps(obj, ensure_ascii=False).encode("utf-8")
        self.send_response(code); self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(data))); self.end_headers(); self.wfile.write(data)

    def do_GET(self):
        u = urllib.parse.urlparse(self.path)
        q = {k: v[0] for k, v in urllib.parse.parse_qs(u.query).items()}
        if u.path == "/targets": reload_code()
        self._go(ROUTES_GET.get(u.path), q)

    def do_POST(self):
        n = int(self.headers.get("Content-Length") or 0)
        body = json.loads(self.rfile.read(n).decode("utf-8") or "{}")
        reload_code()   # 고친 코드를 worker를 다시 켜지 않고 바로 쓴다
        self._go(ROUTES_POST.get(urllib.parse.urlparse(self.path).path), body)

    def _go(self, fn, arg):
        if not fn: return self._send(404, dict(error="없는 경로"))
        try: self._send(200, fn(arg))
        except Exception as e:
            traceback.print_exc()
            try:   # 오류를 파일에도 남겨 원격으로 볼 수 있게 한다
                (ROOT / "pipeline" / "state").mkdir(parents=True, exist_ok=True)
                with open(ROOT / "pipeline" / "state" / "worker.log", "a", encoding="utf-8") as f:
                    f.write(f"\n--- {self.path}\n{traceback.format_exc()}")
            except Exception: pass
            self._send(500, dict(error=str(e)))

    def log_message(self, fmt, *a): print("[worker]", fmt % a)


def main():
    host, port = CFG["worker"]["host"], CFG["worker"]["port"]
    print(f"학문탐색 지도 worker: http://{host}:{port}  (n8n에서는 http://host.docker.internal:{port})")
    ThreadingHTTPServer((host, port), H).serve_forever()


if __name__ == "__main__":
    main()
