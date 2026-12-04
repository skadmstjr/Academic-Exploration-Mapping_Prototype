"""지금 지도(map/bundle.json)를 읽어 이름 찾기, 학문 찾기, 이어짐 확인을 한다.
bundle.json은 map/build.py가 만든다."""
import json, re, subprocess, sys
from collections import defaultdict, Counter
from .common import MAP, db, load_config, now

LADDER_PARENT_KINDS = ("단원", "그룹", "하위분야")     # 새 노드를 붙일 수 있는 자리
NEW_NODE_KINDS = ("개념", "방법", "문제", "사건", "저작")   # 사다리에 붙일 수 있는 종류 (edgemodel 구성원 규칙)
STRUCT = {"구성원", "다룬다", "인물", "장소"}


def norm(s):
    """괄호 꼬리표, 띄어쓰기, 가운뎃점을 지워 같은 이름을 맞춘다 (워크플로우 3단계)"""
    s = re.sub(r"\s*\(.*?\)\s*$", "", s or "")
    return re.sub(r"[\s·・‧\-_]", "", s).lower()


def build_map():
    r = subprocess.run([sys.executable, "build.py"], cwd=MAP, capture_output=True, text=True, encoding="utf-8")
    return r.returncode, (r.stdout or "") + (r.stderr or "")


class Catalog:
    def __init__(self, fresh=True):
        if fresh or not (MAP / "bundle.json").exists():   # 지난 실행의 후보까지 반영된 지금 지도를 읽는다
            code, out = build_map()
            if code: raise RuntimeError("지도 빌드 실패:\n" + out[-2000:])
        B = json.loads((MAP / "bundle.json").read_text(encoding="utf-8"))
        self.nodes = {n["id"]: n for n in B["nodes"]}
        self.edges = B["edges"]
        self.idx = defaultdict(list)
        for n in B["nodes"]:
            for nm in [n["name"]] + list(n.get("aliases") or []):
                self.idx[norm(nm)].append(n["id"])
        self.up = defaultdict(list)
        self.linked = set()
        for e in self.edges:
            if e["type"] == "구성원":
                if not e.get("secondary"): self.up[e["source_id"]].insert(0, e["target_id"])
                else: self.up[e["source_id"]].append(e["target_id"])
            self.linked.add((e["source_id"], e["target_id"])); self.linked.add((e["target_id"], e["source_id"]))
        self._disc = {}
        self.ambiguous = {k for k, c in Counter(n["name"] for n in B["nodes"]).items() if c > 1}

    # ---------- 찾기 ----------
    def find(self, name, prefer=("개념", "방법", "문제", "사건", "저작", "인물", "공간", "그룹", "단원", "하위분야", "학문")):
        ids = self.idx.get(norm(name), [])
        if not ids: return None
        return sorted(ids, key=lambda i: prefer.index(self.nodes[i]["kind"]) if self.nodes[i]["kind"] in prefer else 99)[0]

    def ref(self, node_id):
        """링크 파일에 쓰는 이름. 이름이 겹치면 '이름#종류'"""
        n = self.nodes[node_id]
        return f"{n['name']}#{n['kind']}" if n["name"] in self.ambiguous else n["name"]

    def ancestors(self, i, limit=12):
        out, p, g = [], i, 0
        while g < limit:
            ps = self.up.get(p)
            if not ps: break
            p = ps[0]; out.append(p)
            if self.nodes[p]["kind"] == "학문": break
            g += 1
        return out

    def discipline(self, i):
        if i in self._disc: return self._disc[i]
        d = self.nodes[i]["name"] if self.nodes[i]["kind"] == "학문" else next(
            (self.nodes[a]["name"] for a in self.ancestors(i) if self.nodes[a]["kind"] == "학문"), None)
        self._disc[i] = d
        return d

    def path(self, i):
        return " › ".join(self.nodes[a]["name"] for a in reversed(self.ancestors(i)))

    def is_linked(self, a, b):
        return (a, b) in self.linked or b in self.ancestors(a) or a in self.ancestors(b)

    def parents_in(self, discipline):
        """그 학문 아래에서 새 노드를 붙일 수 있는 자리 (단원·묶음·분야)"""
        out = []
        for i, n in self.nodes.items():
            if n["kind"] in LADDER_PARENT_KINDS and self.discipline(i) == discipline:
                out.append(i)
        return out

    def disciplines(self):
        return sorted(n["name"] for n in self.nodes.values() if n["kind"] == "학문")

    # ---------- 대상 정하기 (워크플로우 1단계) ----------
    def targets(self, limit=20, per_discipline=3, only=None, skip=()):
        """씨앗 고르기. 다른 학문과 이어진 간선이 적은 학문을 앞에 두되, 모든 학문을 돌아가며 고른다.
        한 번 수집해 본 개념(skip)은 다시 고르지 않아서, 돌릴 때마다 새 개념을 가져온다."""
        cross = Counter()
        deg = Counter()
        for e in self.edges:
            if e["type"] in STRUCT: continue
            da, db_ = self.discipline(e["source_id"]), self.discipline(e["target_id"])
            deg[e["source_id"]] += 1; deg[e["target_id"]] += 1
            if da and db_ and da != db_: cross[da] += 1; cross[db_] += 1
        skip = {norm(x) for x in skip}
        discs = [d for d in self.disciplines() if not only or d in only]
        discs.sort(key=lambda d: cross[d])
        with db() as c:   # 위키백과 문서가 없거나 동음이의 문서였던 이름은 다시 고르지 않는다
            c.execute("create table if not exists seed_skip (name text primary key, reason text, created real)")
            bad = {norm(r[0]) for r in c.execute("select name from seed_skip")}
        pools = {}
        for d in discs:
            cands = [i for i, n in self.nodes.items() if n["kind"] in ("개념", "방법", "문제") and self.discipline(i) == d
                     and norm(n["name"]) not in skip and norm(n["name"]) not in bad and len(n["name"]) >= 2
                     and not re.search(r"[와과] |·|,|및|\(", n["name"])]   # 「정악과 민속악」 같은 묶음 이름은 문서가 없다
            cands.sort(key=lambda i: deg[i])          # 이어진 간선이 적은 개념부터
            pools[d] = cands
        order = []
        for k in range(per_discipline * 4):           # 학문마다 1개씩 돌아가며 줄을 세운다 (넉넉히)
            for d in discs:
                if k < len(pools[d]): order.append((d, pools[d][k]))
        seeds, per = [], Counter()
        # 목표 채우기: 세미나가 정한 목표 개념과, 그 목표의 선행 개념으로 고른 것(지도에 아직 없을 수 있다)을 먼저 가져온다
        cfg = load_config(); gcfg = cfg.get("goals", {})
        with db() as c:
            for g in gcfg.get("targets", []):
                c.execute("insert or ignore into goals values (?,?,?,?,?,?)", (g, 0, None, None, "pending", now()))
            pend = [r[0] for r in c.execute("select name from goals where status='pending' order by depth, created limit ?",
                                            (int(gcfg.get("per_run", 6)),))]
        gchk = wiki_check(pend)
        for g in pend:
            st = gchk.get(g, "unknown")
            if st in ("missing", "disambiguation"):
                with db() as c: c.execute("update goals set status=? where name=?", (st, g))
                continue
            i = self.find(g)
            seeds.append(dict(id=i, name=g, discipline=self.discipline(i) if i else None, cross_edges=0, goal=True))
        limit = max(0, limit - len(seeds)); goal_seeds = seeds; seeds = []
        checked = wiki_check([self.nodes[i]["name"] for _, i in order[:limit * 6]])
        for d, i in order:
            if len(seeds) >= limit: break
            if per[d] >= per_discipline: continue
            nm = self.nodes[i]["name"]
            ok = checked.get(nm, "unknown")
            if ok in ("missing", "disambiguation"):
                with db() as c:
                    c.execute("insert or replace into seed_skip values (?,?,?)", (nm, ok, now()))
                continue
            per[d] += 1
            seeds.append(dict(id=i, name=nm, discipline=d, cross_edges=cross[d]))
        return goal_seeds + seeds



def wiki_check(names):
    """위키백과에 문서가 있는지, 동음이의 문서인지 한 번에 50개씩 묻는다. 못 물으면 빈 결과(모두 그대로 쓴다)."""
    import urllib.parse, urllib.request
    cfg = load_config()
    lang = cfg["crawl"]["wikipedia"]["lang"]
    out = {}
    for k in range(0, len(names), 50):
        part = names[k:k + 50]
        url = f"https://{lang}.wikipedia.org/w/api.php?" + urllib.parse.urlencode(dict(
            action="query", format="json", formatversion=2, redirects=1, prop="pageprops", ppprop="disambiguation",
            titles="|".join(part)))
        try:
            req = urllib.request.Request(url, headers={"User-Agent": cfg["crawl"]["user_agent"]})
            with urllib.request.urlopen(req, timeout=30) as r:
                q = json.loads(r.read().decode("utf-8")).get("query", {})
        except Exception:
            continue
        hop = {x["from"]: x["to"] for x in q.get("normalized", []) + q.get("redirects", [])}
        pages = {p["title"]: p for p in q.get("pages", [])}
        for nm in part:
            t = nm
            for _ in range(3): t = hop.get(t, t)
            p = pages.get(t)
            if p is None: continue
            out[nm] = "missing" if p.get("missing") or p.get("invalid") else \
                      "disambiguation" if "disambiguation" in (p.get("pageprops") or {}) else "ok"
    return out


def wiki_aliases(names):
    """위키백과 넘겨주기 문서 이름을 동의어로 모은다 (코드가 제목을 그대로 옮긴다). 이름 → [동의어]"""
    import urllib.parse, urllib.request
    cfg = load_config(); lang = cfg["crawl"]["wikipedia"]["lang"]
    out = {}
    for k in range(0, len(names), 50):
        part = names[k:k + 50]
        url = f"https://{lang}.wikipedia.org/w/api.php?" + urllib.parse.urlencode(dict(
            action="query", format="json", formatversion=2, redirects=1, prop="redirects|pageprops", ppprop="disambiguation",
            rdlimit="max", rdnamespace=0, titles="|".join(part)))
        try:
            req = urllib.request.Request(url, headers={"User-Agent": cfg["crawl"]["user_agent"]})
            with urllib.request.urlopen(req, timeout=30) as r:
                q = json.loads(r.read().decode("utf-8")).get("query", {})
        except Exception:
            continue
        hop = {x["from"]: x["to"] for x in q.get("normalized", []) + q.get("redirects", [])}
        pages = {p["title"]: p for p in q.get("pages", [])}
        for nm in part:
            t = nm
            for _ in range(3): t = hop.get(t, t)
            p = pages.get(t)
            if not p or p.get("missing") or "disambiguation" in (p.get("pageprops") or {}): out[nm] = []; continue
            al = [t] + [x["title"] for x in p.get("redirects", [])]
            out[nm] = [a for a in dict.fromkeys(al) if norm(a) != norm(nm) and len(a) <= 30 and "(" not in a and not re.search(r"\d{3,}", a)]
    return out
