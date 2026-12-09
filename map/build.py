"""예시 데이터를 만든다.
- data.py: 컴퓨터공학·철학 예시와 인물·장소
- import/member_math_*.json: 세미나원의 선형대수·해석학·집합론 학습 지도 (수학 전체를 이 데이터로 채운다)
출력: seed.sql, index.html(내장 예시 데이터)
"""
import json, uuid, sys, re
from collections import Counter, defaultdict
sys.path.insert(0, sys.path[0])
import data as D
import snu as U
import basis as B
import structure as T
import edgemodel as EM
import groups as GRP
TODAY = "2026-12-02"

NS = uuid.UUID("6f1c2a3e-0000-4000-8000-000000000001")
def nid(kind, name): return str(uuid.uuid5(NS, kind + ":" + name))
def q(s): return "null" if s is None else "'" + str(s).replace("'", "''") + "'"
def arr(a): return "'{" + ",".join('"' + str(x).replace('"', '').replace("'", "''") + '"' for x in a) + "}'"
def num(v): return "null" if v is None else str(v)

nodes, by_name, by_key = [], {}, {}
def add(name, kind, year=None, tags=(), inner=None, color=None, lat=None, lng=None, tier="핵심", level=None, aliases=(), status="확정", **extra):
    if (name, kind) in by_key: raise SystemExit(f"중복: {name} ({kind})")
    n = dict(id=nid(kind, name), name=name, kind=kind, year=year, year_end=None, hashtags=list(tags), aliases=list(aliases),
             inner_view=inner, pos_x=None, pos_y=None, lat=lat, lng=lng, color=color, tier=tier, level=level, status=status,
             kdc=None, division_basis=None, course_code=None, credits=None, year_level=None, semester=None, requirement=None, url=None)
    n.update(extra)
    nodes.append(n); by_key[(name, kind)] = n
    by_name.setdefault(name, n)
    return n

edges, seen_edges = [], set()
CTX = dict(author="자동 생성", evidence=None)   # 4층 근거: 지금 만드는 간선의 작성자와 출처
def link_ids(a_id, t, b_id, label=None, grade="권장", status="확정", frames=(), evidence=None, author=None):
    k = (a_id, b_id, t)
    if k in seen_edges or a_id == b_id: return
    seen_edges.add(k)
    edges.append(dict(id=str(uuid.uuid5(NS, "|".join(k))), source_id=a_id, target_id=b_id, type=t, label=label,
                      evidence=evidence or CTX["evidence"], author=author or CTX["author"], grade=grade, status=status, basis=None, frames=list(frames)))
def link(a, t, b, label=None, **kw):
    for x in (a, b):
        if x not in by_name: raise SystemExit("없는 노드: " + x)
    link_ids(by_name[a]["id"], t, by_name[b]["id"], label, **kw)

# ---------- 기본 노드 ----------
for name, color, inner in D.DISCIPLINES: add(name, "학문", inner=inner, color=color)
for p, la, lo in D.PLACES: add(p, "공간", inner="시간순", lat=la, lng=lo)
for disc, rows in D.TREE.items():
    for name, kind, year, parent, tags in rows:
        add(name, kind, year, tags, D.INNER_VIEW.get(name), level="학부")

# ---------- 세미나원 수학 데이터 ----------
G = json.load(open("import/member_math_graph.json", encoding="utf-8"))
GR = json.load(open("import/member_math_groups.json", encoding="utf-8"))
TIER = {"core": "핵심", "extension": "확장", "optional": "선택"}
GRADE = {"recommended": "권장", "extension": "확장", "bridge": "분야 간"}
SUB = {"linear": "선형대수", "analysis": "해석학", "set": "집합론·측도론"}
for s in SUB.values(): add(s, "하위분야", level="학부")
RESEARCH = {"stSolovay", "stShelah"}
mid = {}   # 세미나원 id → 우리 노드
for g in GR["groups"]:
    kind = "개념" if g["id"] in RESEARCH else "그룹"
    name = g["label"] if (g["label"], kind) not in by_key else g["label"] + " 묶음"
    mid[g["id"]] = add(name, kind, tier=TIER.get(g["status"], "핵심"), level="연구" if g["id"] in RESEARCH else "학부",
                       tags=["연구 논문"] if g["id"] in RESEARCH else [],
                       notes=[dict(ctx=None, text=g["note"])] if g.get("note") else [],   # 세미나원 설명은 고치지 않고 그대로 옮긴다
                       key_terms=list(g.get("keyTerms") or []), sec_range=g.get("subtitle"))
dup = {l for l, c in Counter(n["label"] for n in G["nodes"]).items() if c > 1}
for n in G["nodes"]:
    name = n["label"] + (f" ({SUB[n['book']]})" if n["label"] in dup else "")
    if (name, "개념") in by_key: name += " (수학)"
    _bk = {"linear": "선형", "analysis": "해석"}.get(n["book"], "")
    mid[n["id"]] = add(name, "개념", tier=TIER[n["status"]], level="학부", aliases=n.get("aliases") or [],
                       notes=[dict(ctx=SUB[n["book"]], text=n["note"])] if n.get("note") else [],
                       rel_secs=[["m:friedberg" if n["book"] == "linear" else "m:analysis2011", x] for x in (n.get("relatedSections") or [])])
group_of = defaultdict(list)
for g in GR["groups"]:
    if g["id"] in RESEARCH: continue
    for m in set(g["members"] + (g["memberIds"] or [])):
        if m in mid: group_of[m].append(g["id"])
CTX.update(author="세미나원", evidence="seminar:math")
for g in GR["groups"]:   # 묶음 → 하위분야
    link_ids(mid[g["id"]]["id"], "상위", by_name[SUB[g["book"]]]["id"])
for n in G["nodes"]:     # 개념 → 묶음 (여러 묶음이면 여러 상위)
    parents = group_of.get(n["id"]) or []
    if parents:
        for p in parents: link_ids(mid[n["id"]]["id"], "상위", mid[p]["id"])
    else: link_ids(mid[n["id"]]["id"], "상위", by_name[SUB[n["book"]]]["id"])
for s in SUB.values(): link(s, "상위", "수학")
# 학습 간선: 세미나원은 "먼저 → 나중", 우리 선행은 "나중 → 먼저"라서 뒤집는다
for e in G["edges"]:
    link_ids(mid[e["target"]]["id"], "선행", mid[e["source"]]["id"], e.get("reason"), grade=GRADE[e["kind"]])
for e in GR["overviewEdges"]:
    if e["source"] in mid and e["target"] in mid:
        link_ids(mid[e["target"]]["id"], "선행", mid[e["source"]]["id"], e.get("reason"), grade=GRADE.get(e["kind"], "권장"))
for r in G["crossReferences"]:
    link_ids(mid[r["a"]]["id"], "같은 개념", mid[r["b"]]["id"], r.get("reason"), grade="분야 간")
CTX.update(author="자동 생성", evidence=None)

# 인물: 개념 이름 속 인물 이름으로 링크
used_people = set()
people = {p[0]: p for p in D.PEOPLE}
for n in G["nodes"]:
    for kw, person in D.PERSON_KEYWORDS.items():
        if kw in n["label"]: used_people.add(person)
for g in RESEARCH: used_people.add({"stSolovay": "솔로베이", "stShelah": "셸라"}[g])
for a, t, b, _ in D.LINKS:
    for x in (a, b):
        if x in people: used_people.add(x)
for name, year, places in D.PEOPLE:
    if name in used_people: add(name, "인물", year, inner="시간순")
for n in G["nodes"]:
    for kw, person in D.PERSON_KEYWORDS.items():
        if kw in n["label"] and person in by_name: link_ids(mid[n["id"]]["id"], "인물", by_name[person]["id"])
link_ids(mid["stSolovay"]["id"], "인물", by_name["솔로베이"]["id"]); link_ids(mid["stShelah"]["id"], "인물", by_name["셸라"]["id"])

# 출처와 교재 절
sources = [dict(id="m:" + s["id"], title=s["title"], kind="교재" if s["id"] in ("friedberg", "analysis2011") else "논문" if s["id"] in ("solovay1970", "shelah1984") else "강의노트·자료",
                url=s.get("url"), detail=s.get("detail")) for s in G["sources"]]
node_sources = []
for n in G["nodes"]:
    for r in (n.get("refs") or []):
        sec = n["section"] if n["section"] != "ext" else None
        node_sources.append(dict(node_id=mid[n["id"]]["id"], source_id="m:" + r, section=sec, origin=(n.get("sourceOrigins") or [None])[0]))
for g in RESEARCH:
    node_sources.append(dict(node_id=mid[g]["id"], source_id="m:" + ("solovay1970" if g == "stSolovay" else "shelah1984"), section=None, origin="논문 개관"))
sources += [dict(id="snu:colleges", title="서울대학교 교과과정 2024 학부 교과목 목록의 학과(부) 구분", kind="학교 자료", url="https://www.snu.ac.kr/webdata/uploads/kor/file/2025/04/Undergraduate_Course_List_2024.pdf", detail="2026-12 확인. 연합·연계전공은 뺐다."),
            dict(id="snu:cse", title="서울대학교 컴퓨터공학부 학부 교과목, 2026학번 전공 이수 표준 형태", kind="학교 자료", url="https://cse.snu.ac.kr/ko/academics/undergraduate/curriculum", detail=None),
            dict(id="snu:math", title="서울대 자연과학대학 학생회 전공백서 「수리과학부 전공 교과목」(2025), 서울대 교과과정 요람 수리과학부(2020)", kind="학교 자료", url="https://snucns.oopy.io/1ca85298-0ebf-807d-8934-ca456f986217", detail="학생회 표에 없는 4학년 과목은 요람에서 이름만 가져왔고 학기는 추정이다."),
            dict(id="snu:philo", title="서울대 철학과 이수표준형태(2024)를 옮긴 게시물", kind="학교 자료", url="https://yabrielus.blogspot.com/2024/04/standard-curriculum.html", detail="학년은 교과목번호 앞자리로 추정했다. 학과 원본으로 확인해야 한다.")]
sources.append(dict(id="seminar:math", title="세미나원 작성, 「선형대수·해석학·집합론 학습 지도」 v4.0, 2026-11-18", kind="세미나 자료", url=None,
                    detail="수학 노드와 선행 간선 전체의 원본. 학습 간선은 제안된 학습 순서이며 모두 논리적 필수 조건은 아니다."))
for n in G["nodes"]: node_sources.append(dict(node_id=mid[n["id"]]["id"], source_id="seminar:math", section=None, origin="세미나원 지도"))

# ---------- 컴퓨터공학·철학 상위와 링크 ----------
for disc, rows in D.TREE.items():
    for name, kind, year, parent, tags in rows:
        if parent: link(name, "상위", parent)
for name, _, places in D.PEOPLE:
    if name in by_name and by_name[name]["kind"] == "인물":
        for p in places: link(name, "공간", p)
types = {t[0] for t in D.EDGE_TYPES}
for a, t, b, label in D.LINKS:
    if t not in types: raise SystemExit("없는 간선 종류: " + t)
    link(a, t, b, label, status="후보" if (a, t, b) in D.CANDIDATE else "확정")

# ---------- 랑가나단 원칙: 단원 재분류 (structure.py) ----------
def find(name):
    for k in ("그룹", "개념", "문제", "방법", "하위분야"):
        if (name, k) in by_key: return by_key[(name, k)]
    raise SystemExit("없는 노드: " + name)
def relink(child_id, old_parent, new_parent):
    before = len(edges)
    edges[:] = [e for e in edges if not (e["type"] == "상위" and e["source_id"] == child_id and e["target_id"] == old_parent)]
    if len(edges) == before: raise SystemExit(f"옮길 상위 링크가 없다: {byid_tmp(child_id)} → {byid_tmp(old_parent)}")
    seen_edges.discard((child_id, old_parent, "상위")); link_ids(child_id, "상위", new_parent)
byid_tmp = lambda i: next((n["name"] for n in nodes if n["id"] == i), i)
for sub, disc in T.NEW_SUBFIELDS:
    n = add(sub, "하위분야", status="후보"); link_ids(n["id"], "상위", by_key[(disc, "학문")]["id"])
old = by_key[(T.MOVED_FROM, "하위분야")]["id"]
for g, tgt in T.MOVES.items():
    gid = find(g)["id"]; relink(gid, old, by_key[(tgt, "하위분야")]["id"])
    link_ids(gid, "사용한다", old, "선형대수 교재의 확장 주제였다", grade="분야 간", status="후보")
for sub, (basis, units) in T.UNITS.items():
    sn = by_key[(sub, "하위분야")]; sn["division_basis"] = basis
    for uname, kids in units:
        u = add(uname, "단원", status="후보", division_basis=T.UNIT_BASIS.get(sub))
        link_ids(u["id"], "상위", sn["id"])
        for k in kids: relink(find(k)["id"], sn["id"], u["id"])
for d, b in T.DISC_BASIS.items(): by_key[(d, "학문")]["division_basis"] = b
# 시대사조
D.EDGE_TYPES += [("시대 구분", "메타데이터", "메타데이터", True, None)]
D.EDGE_DESC["시대 구분"] = "시대·사조 노드에서 그 구분을 쓰는 학문으로 건다. 학문이 없는 시대는 모든 학문에 공통이다."
for name, y0, y1, disc in T.ERAS:
    e = add(name, "시대", year=y0, year_end=y1, status="검토")
    if disc: link_ids(e["id"], "시대 구분", by_key[(disc, "학문")]["id"])

# ---------- 서울대 단과대학·전공·교과과정 ----------
D.EDGE_TYPES += [("배운다", "관계", "위계", True, None), ("전공 학문", "메타데이터", "메타데이터", True, None)]
D.EDGE_DESC.update({"배운다": "개념 묶음이나 하위 분야에서 그것을 배우는 강의로 건다. 강의 안의 개념 지도를 펼칠 때 쓴다.",
                    "전공 학문": "전공에서 그 전공이 다루는 학문으로 건다."})
for name, code in U.KDC.items():
    hit = [n for n in nodes if n["name"] == name and n["kind"] in ("학문", "하위분야")]
    for n in hit: n["kdc"] = code
SRC_OF = {"컴퓨터공학부": "snu:cse", "수리과학부": "snu:math", "철학과": "snu:philo"}
course = {}
CTX.update(evidence="snu:colleges")
for col, majors in U.COLLEGES:
    c = add(col, "단과대학", level="학부")
    for m in majors:
        mk = (m, "전공")
        mn = add(m, "전공", level="학부", url=U.MAJOR_URL.get(m), status="확정")
        link_ids(mn["id"], "상위", c["id"])
        if m in U.MAJOR_DISC: link_ids(mn["id"], "전공 학문", by_key[(U.MAJOR_DISC[m], "학문")]["id"])
for m, rows in U.COURSES.items():
    mn = by_key[(m, "전공")]
    for code, name, yr, sem, cr, req, st in rows:
        key = name if (name, "강의") not in by_key else f"{name} ({m})"
        cn = add(key, "강의", level="학부", status=st, course_code=code, credits=cr, year_level=yr, semester=sem, requirement=req, url=U.MAJOR_URL[m])
        course[(m, name)] = cn
        link_ids(cn["id"], "상위", mn["id"], evidence=SRC_OF[m])
for m, later, first, st in U.SEQUELS:
    link_ids(course[(m, later)]["id"], "선행", course[(m, first)]["id"], "연속과목", status=st, evidence=SRC_OF[m])
CTX.update(evidence=None)
def chapter(sec):
    m = re.match(r"^(?:A:)?(\d+)", sec or ""); return int(m.group(1)) if m else None
for g in GR["groups"]:   # 세미나원 묶음 → 강의 (교재 장 번호의 최빈값)
    if g["id"] in RESEARCH: continue
    secs = [chapter(next((x["section"] for x in G["nodes"] if x["id"] == mm), None)) for mm in set(g["members"] + (g["memberIds"] or []))]
    secs = [x for x in secs if x]
    rule = U.LEARN_RULES_LINEAR if g["book"] == "linear" else U.LEARN_RULES_ANALYSIS if g["book"] == "analysis" else {}
    tgt = rule.get(Counter(secs).most_common(1)[0][0]) if secs and rule else None
    tgt = tgt or U.LEARN_EXTRA.get(("수리과학부", g["label"]))
    if tgt: link_ids(mid[g["id"]]["id"], "배운다", course[("수리과학부", tgt)]["id"], status="후보")
for (m, gname), cname in U.LEARN_EXTRA.items():
    if m == "수리과학부": continue
    src = by_key.get((gname, "하위분야")) or by_key.get((gname, "그룹"))
    if not src: raise SystemExit("없는 묶음: " + gname)
    link_ids(src["id"], "배운다", course[(m, cname)]["id"], status="후보")

# ---------- 전공별 데이터 (majors/*.json) ----------
# 세미나원 설계표와 서울대 2024 교과과정(교과목 목록·과목개요)을 바탕으로 만든 전공 데이터를 읽는다.
# 형식은 majors/README.md. 자동 태깅 규칙도 여기 있다.
import glob as _glob
ERA = [(500, "고대"), (1500, "중세"), (1800, "근대"), (10**5, "현대")]
def era_of(y): return next(n for lim, n in ERA if y < lim)
MAJOR_FILES = sorted(_glob.glob("majors/*.json")); PENDING = []
# 장소는 파일 순서와 상관없이 먼저 모두 만든다 (인물이 다른 파일의 장소를 가리킬 수 있다)
for _fp in MAJOR_FILES:
    for pl, la, lo in json.load(open(_fp, encoding="utf-8")).get("places", []):
        if (pl, "공간") not in by_key: add(pl, "공간", inner="시간순", lat=la, lng=lo)
for fpath in MAJOR_FILES:
    M = json.load(open(fpath, encoding="utf-8"))
    dname, dsc = M["discipline"]["name"], M["discipline"]
    if (dname, "학문") in by_key: raise SystemExit(f"{fpath}: 이미 있는 학문 {dname}")
    dn = add(dname, "학문", inner=dsc.get("inner_view", "선후관계"), color=dsc["color"], status=dsc.get("status", "검토"),
             division_basis=dsc.get("basis"), kdc=dsc.get("kdc"))
    for sid in M["sources"]:
        if any(x["id"] == sid["id"] for x in sources): continue
        sources.append(dict(id=sid["id"], title=sid["title"], kind=sid.get("kind", "학교 자료"), url=sid.get("url"), detail=sid.get("detail")))
    src_ids = {x["id"] for x in sources}
    CTX.update(evidence=M["sources"][0]["id"])
    mn = by_key[(M["major"], "전공")]
    if M.get("url"): mn["url"] = M["url"]
    link_ids(mn["id"], "전공 학문", dn["id"])
    # 강의
    mc = {}
    for c in M.get("courses", []):
        key = c["name"] if (c["name"], "강의") not in by_key else f"{c['name']} ({M['major']})"
        cn = add(key, "강의", level="학부", status=c.get("status", "확정"), course_code=c.get("code"), credits=c.get("credits"),
                 year_level=c.get("year"), semester=c.get("sem"), requirement=c.get("req"), url=M.get("url"))
        mc[c["name"]] = cn; link_ids(cn["id"], "상위", mn["id"])
        node_sources.append(dict(node_id=cn["id"], source_id=c.get("src", M["sources"][0]["id"]), section=c.get("code"), origin=c.get("topics")))
    # 한 학문을 두 전공이 나눠 가르치는 경우 (의예과·의학과, 수의예과·수의학과)
    for mj, cs in M.get("more_majors", {}).items():
        mn2 = by_key[(mj, "전공")]; link_ids(mn2["id"], "전공 학문", dn["id"])
        for c in cs:
            key = c["name"] if (c["name"], "강의") not in by_key else f"{c['name']} ({mj})"
            cn = add(key, "강의", level="학부", status=c.get("status", "확정"), course_code=c.get("code"), credits=c.get("credits"),
                     year_level=c.get("year"), semester=c.get("sem"), requirement=c.get("req"), url=M.get("url"))
            mc[c["name"]] = cn; link_ids(cn["id"], "상위", mn2["id"])
            node_sources.append(dict(node_id=cn["id"], source_id=c.get("src", M["sources"][0]["id"]), section=c.get("code"), origin=c.get("topics")))
    for later, first, st in M.get("sequels", []):
        link_ids(mc[later]["id"], "선행", mc[first]["id"], "연속과목", status=st)
    # 인물·장소
    for pl, la, lo in M.get("places", []):
        if (pl, "공간") not in by_key: add(pl, "공간", inner="시간순", lat=la, lng=lo)
    for pname, py, pplaces in M.get("people", []):
        if (pname, "인물") not in by_key:
            pn = add(pname, "인물", py, inner="시간순")
            for pl in pplaces: link_ids(pn["id"], "공간", by_key[(pl, "공간")]["id"])
    # 분야 → 단원 → 항목. 이름이 겹치면 "(학문)"을 붙이고 원래 이름은 동의어로 남긴다
    local, thr = {}, set(M.get("threshold", []))
    def put(name, kind, **kw):
        nm = name if (name, kind) not in by_key else f"{name} ({dname})"
        if nm != name: kw["aliases"] = list(kw.get("aliases") or []) + [name]
        n = add(nm, kind, **kw); local.setdefault(name, n); return n
    def courses_of(names): return [mc[x] for x in (names or []) if x in mc]
    def autotags(it, teach):
        t = list(it.get("t", []))
        if teach:
            yrs = [c["year_level"] for c in teach if c["year_level"]]
            if yrs: t.append("학부 입문" if min(yrs) <= 2 else "학부 심화")
            if any(c["requirement"] == "전공필수" for c in teach): t.append("전공필수")
        if it["n"] in thr: t.append("문턱개념")
        if it.get("y") is not None and M.get("era_tags", True): t.append(era_of(it["y"]))
        return list(dict.fromkeys(t))
    def put_item(it, parent, teach):
        kind = it.get("k", "개념")
        if it["n"] in local and local[it["n"]]["kind"] in ("하위분야", "단원"): raise SystemExit(f"{fpath}: 항목 이름이 분야·단원 이름과 같다: {it['n']}")
        n = put(it["n"], kind, year=it.get("y"), tags=autotags(it, teach), tier=it.get("tier", "핵심"), level="학부",
                aliases=it.get("a", []), status=it.get("st", "검토"))
        link_ids(n["id"], "상위", parent["id"])
        node_sources.append(dict(node_id=n["id"], source_id=it.get("src", M["sources"][0]["id"]), section=None, origin=it.get("why")))
        for pp in it.get("p", []): link_ids(n["id"], "인물", by_key[(pp, "인물")]["id"])
    for f in M["fields"]:
        fn = put(f["name"], "하위분야", level="학부", status=f.get("st", "검토"), division_basis=f.get("basis"), kdc=f.get("kdc"))
        link_ids(fn["id"], "상위", dn["id"])
        fteach = courses_of(f.get("learn"))
        for c in fteach: link_ids(fn["id"], "배운다", c["id"], status="검토")
        for u in f.get("units", []):
            un = put(u["name"], "단원", level="학부", status=u.get("st", "검토"), division_basis=u.get("basis"))
            link_ids(un["id"], "상위", fn["id"])
            uteach = courses_of(u.get("learn")) or fteach
            for c in courses_of(u.get("learn")): link_ids(un["id"], "배운다", c["id"], status="검토")
            for it in u["items"]: put_item(it, un, uteach)
        for it in f.get("items", []): put_item(it, fn, fteach)
    def ref(x, local=local, fpath=fpath):   # 파일마다 자기 이름표(local)를 붙잡아 둔다
        if x.startswith("@"):   # 다른 학문에 이미 있는 노드
            x = x[1:]
            for k in ("개념", "방법", "문제", "사건", "저작", "그룹", "단원", "하위분야", "학문", "인물", "공간", "강의"):
                if (x, k) in by_key: return by_key[(x, k)]
            raise SystemExit(f"{fpath}: 없는 노드 @{x}")
        if x in local: return local[x]
        for k in ("개념", "방법", "문제", "사건", "저작", "그룹", "단원", "하위분야", "학문", "인물", "공간"):
            if (x, k) in by_key: return by_key[(x, k)]
        raise SystemExit(f"{fpath}: 없는 노드 {x}")
    def _edges(M=M, ref=ref, fpath=fpath):   # 다른 전공 파일의 노드도 가리킬 수 있게 모든 파일을 읽은 뒤 잇는다
        for a, t, b, label, st, *fr in M.get("edges", []):
            if not EM.known(t): raise SystemExit(f"{fpath}: 없는 간선 종류 {t}")
            tb = by_key[(b[1:] if b.startswith("@") else b, "공간")] if t in ("공간", "장소") and (b.lstrip("@"), "공간") in by_key else ref(b)
            link_ids(ref(a)["id"], t, tb["id"], label, status=st, grade=("분야 간" if t == "같은 개념" else "권장"),
                     frames=EM.parse_frames(fr[0] if fr else "", t), evidence=M["sources"][0]["id"],
                     author="세미나원" if label and "세미나원" in label else "자동 생성")
    PENDING.append(_edges)
    for e, p, w in M.get("axes", []): D.AXES.append((dname, e, p, w))
    if M.get("edge_types"): D.DISCIPLINE_EDGE_TYPES[dname] = M["edge_types"]
    print(f"전공 {M['major']}: 학문 {dname}, 강의 {len(mc)}, 노드 {len(local)}")

for _f in PENDING: _f()
CTX.update(author="자동 생성", evidence=None)

# ---------- 학문 사이 간선과 역할 틀 (links/*.py) ----------
# 전공 파일 밖에서 여러 학문을 잇는 간선을 넣는다. 형식은 전공 스펙과 같다: 'A|종류|B|라벨|상태|틀:출발역할+틀2'
# 노드는 이름으로 찾고(개념 → 방법 → 문제 → 사건 → 저작 → 묶음 → 단원 → 분야 → 학문 순), 이름이 없으면 빌드를 멈춘다.
# FR에는 이미 있는 간선에 틀만 붙인다: '출발|새 종류|도착|틀:출발역할' (새 체계의 이름과 방향)
import runpy as _rp
LINK_FILES = sorted(_glob.glob("links/*.py")); LINK_FRAMES, LINK_RETYPE = [], []
def find_node(x, f):
    if "#" in x:   # 이름이 같은 노드가 종류별로 있으면 '게임이론#방법'처럼 종류를 붙인다
        nm_, k_ = x.split("#")
        if (nm_, k_) in by_key: return by_key[(nm_, k_)]
        raise SystemExit(f"{f}: 없는 노드 {x}")
    for k in ("개념", "방법", "문제", "사건", "저작", "그룹", "단원", "하위분야", "학문", "인물", "공간", "시대", "강의"):
        if (x, k) in by_key: return by_key[(x, k)]
    # 같은 개념을 합친 뒤의 이름(예: 노름)으로 적힌 줄은 합치기 전 이름(노름 (선형대수))으로 찾는다
    for (nm2, k2), n2 in by_key.items():
        if k2 in ("개념", "방법", "문제") and re.sub(r"\s*\([^()]+\)$", "", nm2) == x: return n2
    raise SystemExit(f"{f}: 없는 노드 {x}")
# N에는 새 노드를 넣는다: '이름|종류|부모|동의어,동의어|출처URL' (상태는 후보, 부모에 구성원으로 붙는다. pipeline이 쓴다)
for _lf in LINK_FILES:
    for line in _rp.run_path(_lf).get("N", []):
        nm_, k_, par_, als_, url_ = (line.split("|") + ["", "", "", "", ""])[:5]
        if (nm_, k_) in by_key: continue
        _p = find_node(par_, _lf)
        _n = add(nm_, k_, aliases=[a for a in als_.split(",") if a], status="후보", level="학부", url=url_ or None)
        link_ids(_n["id"], "구성원", _p["id"], status="후보", evidence=_rp.run_path(_lf).get("SOURCE", "claude:links"), author="자동 생성")
# A에는 동의어·검색어를 넣는다: '노드|동의어,동의어' (검색과 동의어 창에 함께 나온다)
for _lf in sorted(_glob.glob("links/*.py")):
    for line in _rp.run_path(_lf).get("A", []):
        nm_, als_ = line.split("|", 1)
        try: _n = find_node(nm_, _lf)
        except SystemExit: continue   # 지도에 없는 노드의 동의어는 건너뛴다
        for a_ in [x.strip() for x in als_.split(",") if x.strip()]:
            if a_ != _n["name"] and a_ not in _n["aliases"]: _n["aliases"].append(a_)
for _lf in LINK_FILES:
    _L = _rp.run_path(_lf)
    _src = _L.get("SOURCE", "claude:links")
    for line in _L.get("E", []):
        a, t, b, *r = line.split("|")
        label, st, fr = (r + ["", "", ""])[:3]
        if not EM.known(t): raise SystemExit(f"{_lf}: 없는 간선 종류 {t}: {line}")
        link_ids(find_node(a, _lf)["id"], t, find_node(b, _lf)["id"], label or None, status=st or "후보",
                 grade="분야 간", frames=EM.parse_frames(fr, t), evidence=_src, author="자동 생성")
    for line in _L.get("FR", []):
        a, t, b, fr = line.split("|")
        LINK_FRAMES.append((_lf, find_node(a, _lf)["id"], t, find_node(b, _lf)["id"], EM.parse_frames(fr, t), line))
    for line in _L.get("RT", []):
        a, t, b = line.split("|")
        LINK_RETYPE.append((_lf, find_node(a, _lf)["id"], t, find_node(b, _lf)["id"], line))
    for sdef in _L.get("SOURCES", []):
        if not any(x["id"] == sdef["id"] for x in sources): sources.append(sdef)
# ---------- 표준 교재 목차 (tocs/*.py) ----------
# 학문마다 많이 쓰는 교재의 목차를 따라 개념을 더한다. 형식:
#   SRC = 출처 정보(id, title, short, url, kind="교재"), DISC = 학문 이름
#   CH = [(장 번호, 장 제목, 하위 분야 이름, ["개념|동의어,동의어|종류|tier", ...]), ...]
#   PRE = ["뒤에 배울 것>먼저 배울 것", ...] (선행), SEQ = 같은 형식 (교재 순서일 뿐인 것), E = ["A|종류|B|라벨"] (그 밖의 관계)
# 이미 그 학문에 있는 개념이면 출처(장)만 더하고, 다른 학문에 같은 이름이 있으면 그 노드를 이 분야에도 소속시킨다(지도는 하나).
TOC_SEC = {}
def _disc_of_map():
    par = defaultdict(list)
    for e in edges:
        if e["type"] in ("상위", "구성원"): par[e["source_id"]].append(e["target_id"])
    kind = {n["id"]: n["kind"] for n in nodes}
    def up(i):
        seen, st = set(), [i]
        while st:
            x = st.pop()
            for q_ in par.get(x, []):
                if q_ in seen: continue
                seen.add(q_)
                if kind.get(q_) == "학문": return q_
                st.append(q_)
        return None
    return up
for _tf in sorted(_glob.glob("tocs/*.py")):
    T = _rp.run_path(_tf); so = dict(T["SRC"]); so.setdefault("kind", "교재")
    if not any(x["id"] == so["id"] for x in sources): sources.append(so)
    dn_ = by_key.get((T["DISC"], "학문"))
    if not dn_: raise SystemExit(f"{_tf}: 없는 학문 {T['DISC']}")
    up_ = _disc_of_map(); dname_ = T["DISC"]
    TOC_SEC[so["id"]] = {str(c[0]): c[1] for c in T["CH"]}
    loc, fcache = {}, {}
    def _field(name):
        if name in fcache: return fcache[name]
        if "/" in name:   # "분야/단원": 분야 아래 단원을 둔다
            base, unit = name.split("/", 1); f0 = _field(base)
            u_ = by_key.get((unit, "단원"))
            if not u_:
                u_ = add(unit, "단원", level="학부", status="검토", division_basis=f"{so.get('short') or so['title']} 목차")
                link_ids(u_["id"], "상위", f0["id"], status="검토", evidence=so["id"], author="자동 생성")
            u_["_field"] = f0["id"]; fcache[name] = u_; return u_
        fcache[name] = _field0(name); return fcache[name]
    def _field0(name):
        for nm_ in (name, f"{name} ({dname_})"):
            f_ = by_key.get((nm_, "하위분야"))
            if f_ and up_(f_["id"]) == dn_["id"]: return f_
        nm_ = name if (name, "하위분야") not in by_key else f"{name} ({dname_})"
        f_ = add(nm_, "하위분야", level="학부", status="검토", aliases=[name] if nm_ != name else [], division_basis=f"{so.get('short') or so['title']} 목차")
        link_ids(f_["id"], "상위", dn_["id"], status="검토", evidence=so["id"], author="자동 생성"); return f_
    def _match(name, als):
        cands = []
        for j_, nm_ in enumerate([name] + als):
            for k_ in ("개념", "방법", "문제", "사건"):
                for key in ((nm_, k_), (f"{nm_} ({dname_})", k_)):
                    if key in by_key: cands.append((j_, by_key[key]))
        for j_, n_ in cands:
            if up_(n_["id"]) == dn_["id"]: return n_, True
        # 다른 학문의 노드는 이름이 똑같을 때만 같은 개념으로 본다 (동의어가 겹치는 것은 다른 개념일 수 있다)
        for j_, n_ in cands:
            if j_ == 0: return n_, False
        return None, False
    for sec, title, fname, items in T["CH"]:
        f_ = _field(fname)
        for raw in items:
            nm_, als_, k_, tier_ = (raw.split("|") + ["", "", "", ""])[:4]
            als = [a for a in als_.split(",") if a]
            n_, same = _match(nm_, als)
            if n_ is None:
                n_ = add(nm_, k_ or "개념", tier=tier_ or "핵심", level="학부", aliases=als, status="검토", tags=["교재 목차"])
                link_ids(n_["id"], "상위", f_["id"], status="검토", evidence=so["id"], author="자동 생성")
            elif not same:
                link_ids(n_["id"], "상위", f_["id"], status="후보", evidence=so["id"], author="자동 생성")
            elif f_.get("_field"):   # 분야에 바로 붙어 있던 개념은 새 단원 아래로 옮긴다
                for e_ in edges:
                    if e_["source_id"] == n_["id"] and e_["type"] in ("상위", "구성원") and e_["target_id"] == f_["_field"]: e_["target_id"] = f_["id"]
            for a in als:
                if a != n_["name"] and a not in n_["aliases"]: n_["aliases"].append(a)
            node_sources.append(dict(node_id=n_["id"], source_id=so["id"], section=str(sec), origin=title))
            loc[nm_] = n_
            for a in als: loc.setdefault(a, n_)
    def _find(x):
        if x in loc: return loc[x]
        return find_node(x.lstrip("@"), _tf)
    for key, typ in (("PRE", "선행"), ("SEQ", "교재 순서")):
        for line in T.get(key, []):
            a, b = line.split(">")
            link_ids(_find(a.strip())["id"], typ, _find(b.strip())["id"], None, status="후보", grade="권장", evidence=so["id"], author="자동 생성")
    # 선행으로 이어지지 않은 개념은 앞 장 첫 개념에 '교재 순서'로 붙여 배우는 순서 보기에서 장 순서대로 놓이게 한다
    _inv = set()
    for line in T.get("PRE", []) + T.get("SEQ", []):
        for x in line.split(">"): _inv.add(_find(x.strip())["id"])
    # 앞 장과 같은 분야일 때만 잇는다. 분야가 바뀌면 순서를 알 수 없으므로 나란히 둔다
    _prev = None
    _linked = {frozenset((e["source_id"], e["target_id"])) for e in edges}
    def _seq(x, y):   # 이미 어떤 관계로든 이어진 쌍은 건너뛴다
        if frozenset((x, y)) in _linked: return
        _linked.add(frozenset((x, y))); link_ids(x, "교재 순서", y, None, status="후보", grade="권장", evidence=so["id"], author="자동 생성")
    for sec, title, fname, items in T["CH"]:
        ids_ = [loc[(r.split("|")[0])]["id"] for r in items]
        if _prev and _prev[0] == fname:
            for i_ in ids_:
                if i_ not in _inv and i_ != _prev[1]: _seq(i_, _prev[1])
        elif _prev is None or _prev[0] != fname:
            # 분야의 첫 장: 다음 장(같은 분야)의 첫 개념이 이 장 개념들 뒤에 오게 한다
            nxt = next((c for c in T["CH"] if c[0] != sec and c[2] == fname and T["CH"].index(c) > T["CH"].index((sec, title, fname, items))), None)
            if nxt:
                a_ = loc[nxt[3][0].split("|")[0]]["id"]
                for i_ in ids_:
                    if i_ not in _inv and i_ != a_: _seq(a_, i_)
        if ids_: _prev = (fname, ids_[0])
    for line in T.get("E", []):
        a, t, b, *r = line.split("|")
        if not EM.known(t): raise SystemExit(f"{_tf}: 없는 간선 종류 {t}")
        link_ids(_find(a)["id"], t, _find(b)["id"], (r[0] if r and r[0] else None), status="후보", grade="권장", frames=EM.parse_frames(r[1] if len(r) > 1 else "", t), evidence=so["id"], author="자동 생성")
    print(f"교재 {so.get('short') or so['title']}: {dname_} 개념 {len(set(id(v) for v in loc.values()))}")
# 탐색 경로: 세미나원 "교재 사이 연결" 묶음을 학습 순서대로 세운다
prereq = {t[0]: t[4] for t in D.EDGE_TYPES}
def first_later(e):
    p = prereq.get(e["type"]); return None if not p else ((e["target_id"], e["source_id"]) if p == "target" else (e["source_id"], e["target_id"]))
pairs = [fl for e in edges if (fl := first_later(e))]
# 선행 근거: 기본은 '논리', 교재 목차 순서일 뿐인 연결은 '교재순서' (basis.py)
_nm = {n["id"]: n["name"] for n in nodes}; byid_tmp = lambda i: _nm.get(i, i)
for e in edges:
    fl = first_later(e)
    if not fl: continue
    e["basis"] = "교재순서" if e["type"] == "교재 순서" or (byid_tmp(fl[0]), byid_tmp(fl[1])) in B.TEXTBOOK_ORDER else "논리"
_miss = B.TEXTBOOK_ORDER - {(byid_tmp(a), byid_tmp(b)) for a, b in (first_later(e) for e in edges if first_later(e))}
if _miss: raise SystemExit(f"basis.py에 없는 선행 간선: {_miss}")
paths, path_nodes = [], []
for b in G["bridges"]:
    ids = [mid[x]["id"] for x in b["nodeIds"] if x in mid]; S = set(ids)
    indeg = {i: 0 for i in ids}; out = defaultdict(list)
    for a, c in pairs:
        if a in S and c in S: indeg[c] += 1; out[a].append(c)
    order, qd = [], [i for i in ids if indeg[i] == 0]
    while qd:
        i = qd.pop(0); order.append(i)
        for c in out[i]:
            indeg[c] -= 1
            if indeg[c] == 0: qd.append(c)
    order += [i for i in ids if i not in order]
    paths.append(dict(id="m:" + b["id"], name=b["label"], note=b["note"]))
    path_nodes += [dict(path_id="m:" + b["id"], node_id=i, ord=k + 1) for k, i in enumerate(order)]

for (m, name), cn in course.items(): node_sources.append(dict(node_id=cn["id"], source_id=SRC_OF[m], section=None, origin=None))
for n in nodes:
    if n["kind"] in ("단과대학", "전공"): node_sources.append(dict(node_id=n["id"], source_id="snu:colleges", section=None, origin=None))

# ---------- 검증 ----------
NODE_KINDS = [("단과대학", 1, "단과대학"), ("전공", 2, "전공"), ("학문", 2, "전공"), ("하위분야", 3, "분야"), ("강의", 3, "분야"), ("단원", 4, "단원"), ("그룹", 5, "세부 분야"),
              ("개념", 6, "개념"), ("방법", 6, "개념"), ("문제", 6, "개념"), ("인물", None, "메타데이터"), ("공간", None, "메타데이터"), ("사건", None, "메타데이터"), ("저작", None, "메타데이터"), ("시대", None, "메타데이터")]
DEPTH = {k: d for k, d, _ in NODE_KINDS}
byid = {n["id"]: n for n in nodes}
bad = [(byid[e["source_id"]]["name"], byid[e["target_id"]]["name"]) for e in edges if e["type"] == "상위"
       and DEPTH[byid[e["source_id"]]["kind"]] and DEPTH[byid[e["target_id"]]["kind"]] and DEPTH[byid[e["source_id"]]["kind"]] <= DEPTH[byid[e["target_id"]]["kind"]]]
assert not bad, "단계를 거꾸로 오르는 상위 링크: " + str(bad[:5])
# 랑가나단 원칙 검사 (경고만 낸다) → checks.txt
from collections import defaultdict as _dd
kids_of = _dd(list)
for e in edges:
    if e["type"] == "상위": kids_of[e["target_id"]].append(byid[e["source_id"]])
W = {"구분(자식 2개 이상)": [], "배열 크기(7개 이하)": [], "기준 하나(종류가 섞임)": [], "조절(단계 건너뜀)": []}
for pid, ks in kids_of.items():
    p = byid[pid]
    if p["kind"] not in ("학문", "하위분야", "단원", "그룹"): continue
    if len(ks) == 1: W["구분(자식 2개 이상)"].append(f"{p['name']} → {ks[0]['name']}")
    if len(ks) > 7: W["배열 크기(7개 이하)"].append(f"{p['name']} {len(ks)}개")
    ds = {DEPTH[k["kind"]] for k in ks if DEPTH[k["kind"]]}
    if len(ds) > 1: W["기준 하나(종류가 섞임)"].append(f"{p['name']}: " + ", ".join(sorted({k['kind'] for k in ks})))
    sk = [k["name"] for k in ks if DEPTH[k["kind"]] and DEPTH[k["kind"]] - DEPTH[p["kind"]] > 1]
    if sk: W["조절(단계 건너뜀)"].append(f"{p['name']} 아래 {len(sk)}개")
with open("checks.txt", "w", encoding="utf-8") as f:
    f.write("랑가나단 원칙 검사 (build.py가 만든다)\n")
    for k, v in W.items():
        f.write(f"\n[{k}] {len(v)}곳\n" + "".join(f"- {x}\n" for x in v))
print("원칙 검사:", {k: len(v) for k, v in W.items()})
ids = {n["id"] for n in nodes}
assert all(e["source_id"] in ids and e["target_id"] in ids for e in edges), "끝점 없는 간선"
out = defaultdict(list)
for a, c in pairs: out[a].append(c)
state = {}
def dfs(u, stack):
    state[u] = 1
    for v in out[u]:
        if state.get(v) == 1: raise SystemExit("선행 순환: " + " → ".join(next(n["name"] for n in nodes if n["id"] == x) for x in stack + [v]))
        if not state.get(v): dfs(v, stack + [v])
    state[u] = 2
sys.setrecursionlimit(10000)
for u in list(out):
    if not state.get(u): dfs(u, [u])
rev = {(a, c) for a, c in pairs} & {(c, a) for a, c in pairs}
assert not rev, "중복 역방향 선행"

# ---------- 새 간선 체계로 옮기기 (edgemodel.py) ----------
old_n = len(edges)
edges, edge_frames = EM.migrate(edges, {n["id"]: n["kind"] for n in nodes}, TODAY)
for _lf, sa, t, sb, line in LINK_RETYPE:   # 같은 개념을 다른 종류로 바로잡기 (links/02_retype.py)
    old = [e for e in edges if e["type"] == "같은 개념" and {e["source_id"], e["target_id"]} == {sa, sb}]
    if len(old) != 1: raise SystemExit(f"{_lf}: 바꿀 같은 개념 간선이 없다: {line}")
    o = old[0]; edges.remove(o)
    if EM.TYPES[t]["symmetric"] and sa > sb: sa, sb = sb, sa
    edges.append(dict(o, id=str(uuid.uuid5(EM.NS, f"{sa}|{sb}|{t}")), source_id=sa, target_id=sb, type=t, frames=[], merged_from=["같은 개념"]))
_ek = {(e["source_id"], e["target_id"], e["type"]): e for e in edges}
for _lf in LINK_FILES:   # 간선마다 역할 틀 판정 (links/30_judge.py의 J)
    for line in _rp.run_path(_lf).get("J", []):
        a_, t_, b_, fr_ = line.split("|")
        sa_, sb_ = find_node(a_, _lf)["id"], find_node(b_, _lf)["id"]
        e = _ek.get((sa_, sb_, t_))
        if not e: raise SystemExit(f"{_lf}: 판정할 간선이 없다: {line}")
        if fr_ == "없음": e["frameless"] = True; continue
        for f, r in EM.parse_frames(fr_, t_):
            if [f, r] not in e["frames"]: e["frames"].append([f, r]); edge_frames.append(dict(edge_id=e["id"], frame=f, source_role=r))
for e in edges:   # 종류만으로 정해지는 판정
    if e["type"] in EM.TYPE_FRAME:
        f, r = EM.TYPE_FRAME[e["type"]]
        if [f, r] not in e["frames"]: e["frames"].append([f, r]); edge_frames.append(dict(edge_id=e["id"], frame=f, source_role=r))
    elif e["type"] in EM.NO_FRAME_TYPES and not e["frames"]: e["frameless"] = True
_ek = {(e["source_id"], e["target_id"], e["type"]): e for e in edges}
for _lf, sa, t, sb, frs, line in LINK_FRAMES:   # 이미 있는 간선에 틀 붙이기
    e = _ek.get((sa, sb, t)) or (_ek.get((sb, sa, t)) if EM.TYPES[t]["symmetric"] else None)
    if not e: raise SystemExit(f"{_lf}: 틀을 붙일 간선이 없다: {line}")
    for f, r in frs:
        if [f, r] not in e["frames"]:
            e["frames"].append([f, r]); edge_frames.append(dict(edge_id=e["id"], frame=f, source_role=r))
errs, warns = EM.check(edges, edge_frames, nodes, DEPTH)
with open("checks.txt", "a", encoding="utf-8") as f:
    f.write("\n간선 체계 검사 (edgemodel.py). 1~5번은 어기면 빌드가 멈춘다\n")
    for k, v in sorted(warns.items()):
        f.write(f"\n[{k}] {len(v)}곳\n" + "".join(f"- {x}\n" for x in v[:300]))
_src = {x["id"] for x in sources}
errs.update({"출처 id 없음": [f"{e['type']}: {e['evidence']}" for e in edges if e["evidence"] and e["evidence"] not in _src]} if any(e["evidence"] and e["evidence"] not in _src for e in edges) else {})
if errs: raise SystemExit("간선 검사 실패:\n" + "\n".join(f"[{k}] {len(v)}곳: " + "; ".join(v[:8]) for k, v in errs.items()))
print(f"간선 옮기기: {old_n} → {len(edges)}, 틀 {len(edge_frames)}", "경고", {k: len(v) for k, v in warns.items()})

# ---------- 같은 개념 합치기 ----------
# 교재·학문마다 따로 만들어진 같은 개념(같은 개념 간선으로 이어진 노드들)을 노드 하나로 합친다.
# 검사는 합치기 전(교재마다 따로)에 마쳤다. 원래 어느 교재·학문에 붙어 있던 간선인지는 간선의 ctx(맥락)로 남긴다. 학습 경로는 들어온 맥락의 선행만 따라가서,
# 해석학으로 노름에 온 사람에게 선형대수 교재의 「노름 전에 내적」이 섞이지 않는다. 노름을 직접 찾으면 모든 맥락을 함께 보여 준다.
_byid = {n["id"]: n for n in nodes}
_up1 = {}
for e in edges:
    if e["type"] == "구성원" and not e.get("secondary"): _up1.setdefault(e["source_id"], e["target_id"])
def _ctx_of(i):
    m = re.search(r"\(([^()]+)\)$", _byid[i]["name"])
    if m: return m.group(1)
    p = i
    for _ in range(12):
        p = _up1.get(p)
        if not p: return None
        if _byid[p]["kind"] in ("하위분야", "학문"): return _byid[p]["name"]
    return None
_uf = {}
def _f(x):
    while _uf.get(x, x) != x: x = _uf[x]
    return x
for e in edges:
    if e["type"] == "같은 개념": _uf[_f(e["source_id"])] = _f(e["target_id"])
_groups = defaultdict(list)
for x in list(_uf) + [e["target_id"] for e in edges if e["type"] == "같은 개념"]:
    if x not in _groups[_f(x)]: _groups[_f(x)].append(x)
_base = lambda s_: re.sub(r"\s*\([^()]+\)$", "", s_)
_deg = Counter(x for e in edges for x in (e["source_id"], e["target_id"]))
_to, _ctx, MERGED = {}, {}, []
_names = {(n["name"], n["kind"]): n["id"] for n in nodes}
for _r, mem in _groups.items():
    if len(mem) < 2: continue
    mem.sort(key=lambda i: ("(" in _byid[i]["name"], -_deg[i]))
    keep = _byid[mem[0]]
    for i in mem: _ctx[i] = _ctx_of(i)
    bases = {_base(_byid[i]["name"]) for i in mem}
    cand = bases.pop() if len(bases) == 1 else _base(keep["name"])
    if _names.get((cand, keep["kind"]), keep["id"]) not in mem: cand = keep["name"]
    olds = [_byid[i]["name"] for i in mem]
    keep["name"] = cand
    al = list(keep.get("aliases") or [])
    for i in mem:
        nm_ = _byid[i]["name"] if i != keep["id"] else None
        for a_ in ([_base(nm_)] if nm_ else []) + list(_byid[i].get("aliases") or []):
            if a_ and a_ != cand and a_ not in al: al.append(a_)
    keep["aliases"] = [x for x in al if x != cand]
    keep["contexts"] = sorted({c for c in (_ctx[i] for i in mem) if c})
    keep["notes"] = [x for i in mem for x in (_byid[i].get("notes") or [])]
    keep["rel_secs"] = [list(x) for x in dict.fromkeys(tuple(x) for i in mem for x in (_byid[i].get("rel_secs") or []))]
    keep["xref"] = list(dict.fromkeys(e["label"] for e in edges if e["type"] == "같은 개념" and e.get("label")
                                      and e["source_id"] in mem and e["target_id"] in mem))
    for i in mem[1:]: _to[i] = keep["id"]
    MERGED.append((cand, olds))
_inG = set(_ctx)
_new, _seen, _drop = [], {}, set()
for e in edges:
    a_, b_ = e["source_id"], e["target_id"]
    if e["type"] == "같은 개념" and a_ in _inG and b_ in _inG and _f(a_) == _f(b_): _drop.add(e["id"]); continue
    c_ = _ctx.get(a_) if a_ in _inG else _ctx.get(b_) if b_ in _inG else None
    if a_ in _inG and b_ in _inG and _ctx.get(a_) != _ctx.get(b_): c_ = None
    if e["type"] == "구성원" and a_ in _to: e["secondary"] = True
    a2, b2 = _to.get(a_, a_), _to.get(b_, b_)
    if a2 == b2: _drop.add(e["id"]); continue
    e["source_id"], e["target_id"] = a2, b2
    if c_ and e["type"] not in ("구성원", "다룬다"): e["ctx"] = c_
    k_ = (a2, b2, e["type"])
    if k_ in _seen:
        o_ = _seen[k_]
        if o_.get("ctx") != e.get("ctx"): o_.pop("ctx", None)
        _drop.add(e["id"]); continue
    _seen[k_] = e; _new.append(e)
edges = _new
# 합친 뒤 A가 B보다 먼저이면서 B가 A보다 먼저인 쌍이 생기면 순서를 알 수 없는 것이므로 두 간선을 모두 빼고 나란히 둔다
_ORD = ("선행", "교재 순서")
_pairs = {}
for e in edges:
    if e["type"] in _ORD: _pairs.setdefault((e["source_id"], e["target_id"]), []).append(e)
_par = []
for (a_, b_), es in _pairs.items():
    if a_ < b_ and (b_, a_) in _pairs:
        for e in es + _pairs[(b_, a_)]: _drop.add(e["id"])
        _par.append(f"{_byid[a_]['name']} ↔ {_byid[b_]['name']}")
edges = [e for e in edges if e["id"] not in _drop]
if _par:
    print("순서가 엇갈려 나란히 둔 쌍:", "; ".join(_par))
    with open("checks.txt", "a", encoding="utf-8") as f: f.write(f"\n[순서 엇갈림 → 나란히 둠] {len(_par)}곳\n" + "".join(f"- {x}\n" for x in _par))
edge_frames = [x for x in edge_frames if x["edge_id"] not in _drop]
nodes = [n for n in nodes if n["id"] not in _to]
for x in node_sources: x["node_id"] = _to.get(x["node_id"], x["node_id"])
for x in path_nodes: x["node_id"] = _to.get(x["node_id"], x["node_id"])
for _k in [k for k, v in by_key.items() if v["id"] in _to]: del by_key[_k]
for n in nodes: by_key[(n["name"], n["kind"])] = n
print("같은 개념 합치기:", len(MERGED), "묶음,", len(_to), "노드를 합침. 예:", "; ".join(f"{a} ← {' / '.join(b)}" for a, b in MERGED[:4]))
# ---------- 수준 층 (links의 LEVEL·BASE) ----------
# LEVEL이 있는 링크 파일의 간선에는 lv(수준)를 붙인다. 학습 경로는 기본으로, 그 수준의 간선이 있는 개념에서는 그 간선만 따라가고
# BASE 개념에서 멈춘다. 「증명까지 엄밀하게」를 켜면 모든 선행을 따라간다
_ek2 = {(e["source_id"], e["target_id"], e["type"]): e for e in edges}
LEVELS = []
for _lf in LINK_FILES:
    _L = _rp.run_path(_lf); _lv = _L.get("LEVEL")
    if not _lv: continue
    LEVELS.append(_lv)
    for line in _L.get("E", []):
        a_, t_, b_ = line.split("|")[:3]
        e = _ek2.get((find_node(a_, _lf)["id"], find_node(b_, _lf)["id"], t_))
        if not e: raise SystemExit(f"{_lf}: 수준을 붙일 간선이 없다: {line}")
        if _lv not in e.setdefault("lv", []): e["lv"].append(_lv)
    for nm_ in _L.get("BASE", []):
        n_ = find_node(nm_, _lf)
        if _lv not in n_.setdefault("lv_base", []): n_["lv_base"].append(_lv)

# ---------- 출력 ----------
edge_types = [dict(t) for t in EM.TYPES.values()]
frames = [dict(f) for f in EM.FRAMES.values()]
college_discs = defaultdict(list)   # 단과대학 → 학문 (전공이 다루는 학문)
_kind = {n["id"]: n for n in nodes}
for e in edges:
    if e["type"] == "다룬다" and _kind[e["source_id"]]["kind"] == "전공" and _kind[e["target_id"]]["kind"] == "학문":
        col = next(x["target_id"] for x in edges if x["type"] == "구성원" and x["source_id"] == e["source_id"])
        college_discs[_kind[col]["name"]].append(_kind[e["target_id"]]["name"])
det = []
for f in frames:
    names = []
    for d in f["disciplines"]:
        g = EM.DISC_GROUPS.get(d)
        if g == "*": names += [n["name"] for n in nodes if n["kind"] == "학문"]
        elif g: names += [x for c in ([g] if isinstance(g, str) else g) for x in college_discs[c]]
        else: names += [d]
    for d in dict.fromkeys(names):
        if (d, "학문") not in by_key: raise SystemExit(f"틀 {f['name']}: 없는 학문 {d}")
        det.append(dict(discipline_id=by_key[(d, "학문")]["id"], frame=f["name"]))
axes = [dict(discipline_id=by_name[d]["id"], epistemic=e, purpose=p, weight=w) for d, e, p, w in D.AXES]
groups = [dict(key=k, name=n, tier=t, blurb=b, view=v, ord=i) for i, (k, n, t, b, v) in enumerate(GRP.GROUPS)]
disc_groups = [dict(discipline_id=by_key[(d, "학문")]["id"], grp=g, note=GRP.NOTES.get(d)) for g, ds in GRP.DISC_GROUP.items() for d in ds]
if len(disc_groups) != sum(1 for n in nodes if n["kind"] == "학문"): raise SystemExit("묶음에 들어가지 않은 학문이 있다 (groups.py)")
# 교재 절 제목: 해석개론은 세미나원 자료의 목차를 그대로 쓴다. 프리드버그는 번역판 절 제목 자료가 없어 번호만 쓴다
sec_titles = {"m:analysis2011": {s_["id"]: s_["title"] for ch_ in G["chapters"] for s_ in ch_["sections"]}, **TOC_SEC}
bundle = dict(sec_titles=sec_titles, node_kinds=[dict(name=k, depth=d, depth_name=dn) for k, d, dn in NODE_KINDS], nodes=nodes, edges=edges, edge_types=edge_types,
              frames=frames, edge_frames=edge_frames, discipline_frames=det, discipline_axes=axes, groups=groups, discipline_groups=disc_groups,
              sources=sources, node_sources=node_sources, paths=paths, path_nodes=path_nodes)

L = ["-- 예시 데이터. schema.sql을 먼저 실행한 뒤 실행한다.",
     "-- 수학은 세미나원의 「선형대수·해석학·집합론 학습 지도」 v4.0 데이터를 옮긴 것이다.", "begin;", ""]
def ins(table, cols, rows, fmt):
    if not rows: return
    L.append(f"insert into {table} ({', '.join(cols)}) values")
    L.append(",\n".join("  (" + ", ".join(fmt(r)) + ")" for r in rows) + ";\n")
def tf(b): return str(bool(b)).lower()
def arrn(a): return "null" if a is None else arr(a)
ins("edge_types", ["name", "family", "grp", "direction", "transitive", "is_symmetric", "source_kinds", "target_kinds", "meta", "description", "basis", "ord"], edge_types,
    lambda t: [q(t["name"]), q(t["family"]), q(t["grp"]), q(t["direction"]), q(t["transitive"]), tf(t["symmetric"]), arrn(t["source_kinds"]), arrn(t["target_kinds"]),
               tf(t["meta"]), q(t["description"]), q(t["basis"]), str(t["ord"])])
ins("frames", ["name", "role_a", "role_b", "default_source_role", "fit_types", "basis", "ord"], frames,
    lambda f: [q(f["name"]), q(f["role_a"]), q(f["role_b"]), q(f["default_source_role"]), arr(f["fit_types"]), q(f["basis"]), str(f["ord"])])
ins("nodes", ["id", "name", "kind", "year", "hashtags", "aliases", "inner_view", "color", "lat", "lng", "tier", "level", "status",
              "kdc", "division_basis", "course_code", "credits", "year_level", "semester", "requirement", "url"], nodes,
    lambda n: [q(n["id"]), q(n["name"]), q(n["kind"]), num(n["year"]), arr(n["hashtags"]), arr(n["aliases"]), q(n["inner_view"]), q(n["color"]),
               num(n["lat"]), num(n["lng"]), q(n["tier"]), q(n["level"]), q(n["status"]),
               q(n["kdc"]), q(n["division_basis"]), q(n["course_code"]), num(n["credits"]), num(n["year_level"]), num(n["semester"]), q(n["requirement"]), q(n["url"])])
ins("sources", ["id", "title", "kind", "url", "detail"], sources, lambda s: [q(s["id"]), q(s["title"]), q(s["kind"]), q(s["url"]), q(s["detail"])])
ins("edges", ["id", "source_id", "target_id", "type", "label", "evidence", "author", "status", "updated_on", "grade", "secondary", "frameless"], edges,
    lambda e: [q(e["id"]), q(e["source_id"]), q(e["target_id"]), q(e["type"]), q(e["label"]), q(e["evidence"]), q(e["author"]), q(e["status"]),
               q(e["updated_on"]), q(e["grade"]), tf(e["secondary"]), tf(e.get("frameless"))])
ins("edge_frames", ["edge_id", "frame", "source_role"], edge_frames, lambda x: [q(x["edge_id"]), q(x["frame"]), q(x["source_role"])])
ins("discipline_frames", ["discipline_id", "frame"], det, lambda x: [q(x["discipline_id"]), q(x["frame"])])
ins("groups", ["key", "name", "tier", "blurb", "view", "ord"], groups, lambda g: [q(g["key"]), q(g["name"]), str(g["tier"]), q(g["blurb"]), q(g["view"]), str(g["ord"])])
ins("discipline_groups", ["discipline_id", "grp", "note"], disc_groups, lambda x: [q(x["discipline_id"]), q(x["grp"]), q(x["note"])])
ins("discipline_axes", ["discipline_id", "epistemic", "purpose", "weight"], axes,
    lambda x: [q(x["discipline_id"]), q(x["epistemic"]), q(x["purpose"]), str(x["weight"])])
ins("node_sources", ["node_id", "source_id", "section", "origin"], node_sources,
    lambda x: [q(x["node_id"]), q(x["source_id"]), q(x["section"]), q(x["origin"])])
ins("paths", ["id", "name", "note"], paths, lambda x: [q(x["id"]), q(x["name"]), q(x["note"])])
ins("path_nodes", ["path_id", "node_id", "ord"], path_nodes, lambda x: [q(x["path_id"]), q(x["node_id"]), str(x["ord"])])
L.append("commit;")
open("seed.sql", "w", encoding="utf-8").write("\n".join(L) + "\n")

json.dump(bundle, open("bundle.json", "w", encoding="utf-8"), ensure_ascii=False)   # pipeline이 지금 지도를 읽는다
html = open("index.template.html", encoding="utf-8").read()
payload = json.dumps(bundle, ensure_ascii=False).replace("</", "<\\/")
land = open("land.json", encoding="utf-8").read()
open("index.html", "w", encoding="utf-8").write(html.replace("/*__SAMPLE_DATA__*/null", payload).replace("/*__LAND__*/null", land))
print("nodes", len(nodes), dict(Counter(n["kind"] for n in nodes)))
print("edges", len(edges), dict(Counter(e["type"] for e in edges)))
print("grades", dict(Counter(e["grade"] for e in edges)), "tiers", dict(Counter(n["tier"] for n in nodes)))
print("sources", len(sources), "node_sources", len(node_sources), "paths", [(p["name"], sum(1 for x in path_nodes if x["path_id"] == p["id"])) for p in paths])
