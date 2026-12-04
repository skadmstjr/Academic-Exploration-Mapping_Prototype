"""모은 글에서 노드·간선 후보를 만든다 (워크플로우 2~6단계).
코드가 후보 쌍과 선택지를 만들고, 판정기(Jev)는 선택지 가운데 하나만 고른다.
선택지에는 지도에 있는 노드와 edgemodel의 종류·틀만 들어가므로 판정기가 없는 것을 지어낼 수 없다."""
import json, re, sys
from .common import MAP, db, now, clean
from .catalog import Catalog, norm, NEW_NODE_KINDS

sys.path.insert(0, str(MAP))
import edgemodel as EM   # noqa: E402

# 종류마다 「A → B」 방향으로 읽는 문장. 기대는 쪽이 출발 (edgemodel 방향 규칙)
REL = {
    "같은 개념": "{A와} {B는} 이름만 다른 같은 개념이다. 바꿔 써도 뜻이 같다",
    "유사": "{A와} {B는} 겹치지만 범위나 관점이 다르다",
    "대립": "{A와} {B는} 서로 맞서는 개념이다",
    "종류": "{A는} {B}의 한 종류다",
    "사례": "{A는} {B}의 구체적인 사례다",
    "선행": "{A을} 이해하려면 {B을} 먼저 알아야 한다",
    "원인": "{B} 때문에 {A가} 일어난다",
    "지지": "{B가} {A을} 뒷받침하는 근거다",
    "반박": "{A가} {B을} 반박한다",
    "발전": "{A는} {B을} 이어받아 넓힌 이론이다",
    "사용": "{A가} {B을} 도구나 방법으로 쓴다",
    "응용": "{A는} {B}의 원리를 다른 영역에 적용한 것이다",
    "구현": "{A는} {B을} 실제로 구현한 것이다",
    "영향": "{A는} {B}의 영향을 받았다",
    "인물": "{B는} {A을} 만들거나 이끈 인물이다",
    "장소": "{A는} {B}에서 일어나거나 만들어졌다",
}
_JOSA = {"을": ("을", "를"), "는": ("은", "는"), "가": ("이", "가"), "와": ("과", "와")}


def _josa(word, j):
    last = word.rstrip(")）")[-1:] if word else ""
    if "가" <= last <= "힣":
        has = (ord(last) - 0xAC00) % 28 != 0
    else:
        has = last.lower() in "lmnr0136789"   # 영문·숫자는 대강 읽는 소리로
    a, b = _JOSA[j]
    return word + (a if has else b)


def say(t, A, B):
    """'{A을} 이해하려면 {B을}' 같은 틀에 이름과 맞는 조사를 넣는다"""
    out = REL[t]
    for key, val in (("A", A), ("B", B)):
        for j in _JOSA: out = out.replace("{" + key + j + "}", _josa(val, j))
        out = out.replace("{" + key + "}", val)
    return out


NONE_KEY = "없음"
NONE_TEXT = "의미 있는 관계가 아니거나 이름만 같다. 단순히 함께 언급될 뿐이다"
KIND_TEXT = {"개념": "정의·정리·이론·현상 같은 학습 개념", "방법": "연구·분석·설계 방법이나 기법", "문제": "풀어야 할 대표 문제",
             "사건": "역사적 사건", "저작": "책·논문 같은 저작", "인물": "사람", "공간": "장소·지역", "시대": "시대 구분",
             "학습 대상 아님": "학문의 학습 내용이 아니다 (동음이의어, 일반 단어, 목록 문서 등)"}


def _kind_ok(t, ks, kt):
    T = EM.TYPES[t]
    return (not T["source_kinds"] or ks in T["source_kinds"]) and (not T["target_kinds"] or kt in T["target_kinds"])


def relation_question(a, b, ka, kb):
    crit = {}
    for t, txt in REL.items():
        sym = EM.TYPES[t]["symmetric"]
        if _kind_ok(t, ka, kb): crit[f"{t}:AB"] = say(t, a, b)
        if not sym and _kind_ok(t, kb, ka): crit[f"{t}:BA"] = say(t, b, a)
    crit[NONE_KEY] = NONE_TEXT
    return {"type": "choice", "instructions": f"「{a}」와 「{b}」 사이의 관계로 가장 맞는 것을 고른다. 확실하지 않으면 「없음」을 고른다.", "criteria": crit}


def frame_question(t, src, tgt):
    crit = {}
    for f in EM.FRAMES.values():
        if t not in f["fit_types"]: continue
        for role in (f["role_a"], f["role_b"]):
            other = EM.other_role(f["name"], role)
            crit[f"{f['name']}:{role}"] = f"{_josa(src, '가')} {role}, {_josa(tgt, '가')} {other}다 ({f['name']})"
    if not crit: return None
    crit[NONE_KEY] = "역할로 나뉘지 않는다. 맞는 틀이 없다"
    return {"type": "choice", "instructions": f"간선 「{src} → {tgt}」({t})를 어떤 사고방식의 틀로 읽을 수 있는지 고른다. 배우는 순서일 뿐이면 기초–심화다.", "criteria": crit}


def node_questions(name, context, disc_choices):
    q = {"kind": {"type": "choice", "instructions": f"「{name}」은 무엇인가?", "criteria": dict(KIND_TEXT)}}
    if disc_choices:
        crit = {d: None for d in disc_choices}; crit["모르겠음"] = "어느 학문의 내용인지 판단하기 어렵다"
        q["discipline"] = {"type": "choice", "instructions": f"「{name}」을 주로 배우는 학문은?", "criteria": crit}
    return q


class Proposer:
    def __init__(self, cfg, run, decider, catalog=None):
        self.cfg, self.run, self.D = cfg, run, decider
        self.C = catalog or Catalog()
        self.lim = cfg["limits"]
        self.new_nodes = {}   # norm(이름) → 후보 노드 (이번 실행에서 만든 것)
        self.judge_log = []

    def node_of(self, title):
        i = self.C.find(title)
        return ("old", i) if i else None

    def _save(self, kind, payload, conf, status="proposed", reason=None):
        with db() as c:
            c.execute("insert into proposals (run, kind, payload, status, reason, confidence, created) values (?,?,?,?,?,?,?)",
                      (self.run, kind, json.dumps(payload, ensure_ascii=False), status, reason, conf, now()))

    def new_node(self, name, context, seed_disc, url):
        """지도에 없는 이름을 노드 후보로 만든다: 종류·학문을 고르고, 그 학문 안에서 붙일 자리를 고른다"""
        key = norm(name)
        if key in self.new_nodes: return self.new_nodes[key]
        discs = [seed_disc] + [d for d in self.cfg["limits"].get("extra_disciplines", []) if d != seed_disc]
        a = self.D.decide({"name": name, "context": context[:1500]}, node_questions(name, context, discs))["answers"]
        kind = (a.get("kind") or {}).get("choice"); kc = (a.get("kind") or {}).get("confidence", 0)
        disc = (a.get("discipline") or {}).get("choice", seed_disc)
        if kind not in NEW_NODE_KINDS or disc in (None, "모르겠음") or kc < self.lim["min_confidence"]:
            self._save("node", dict(name=name, kind=kind, discipline=disc, url=url), kc, "skipped", "종류·학문이 지도에 붙일 수 없거나 확신이 낮다")
            self.new_nodes[key] = None; return None
        parents = self.C.parents_in(disc)[:254]
        if not parents:
            self.new_nodes[key] = None; return None
        crit = {f"p{k}": self.C.path(p) + " › " + self.C.nodes[p]["name"] for k, p in enumerate(parents)}
        pa = self.D.decide({"name": name, "kind": kind, "context": context[:1500]},
                           {"parent": {"type": "choice", "instructions": f"「{name}」을 넣을 자리로 가장 맞는 단원·묶음을 고른다.", "criteria": crit}})["answers"].get("parent", {})
        if not pa.get("choice") in crit:
            self.new_nodes[key] = None; return None
        parent = parents[int(pa["choice"][1:])]
        node = dict(name=clean(name), kind=kind, discipline=disc, parent=parent, parent_ref=self.C.ref(parent), url=url,
                    confidence=min(kc, pa.get("confidence", 0)))
        self._save("node", node, node["confidence"])
        self.new_nodes[key] = node
        return node

    def edges_for(self, item, a_ref, a_name, a_kind, a_id):
        """글 안에서 지도에 있는 노드를 찾아 쌍마다 관계를 판정한다"""
        text = item.get("text") or ""
        cands, seen = [], set()
        for t in (item.get("links") or []):
            i = self.C.find(t)
            if not i or i == a_id or i in seen or len(self.C.nodes[i]["name"]) < 2: continue   # 「명」「청」 같은 한 글자 이름은 우연히 겹친다
            if self.C.nodes[i]["kind"] in ("학문", "단원", "그룹", "하위분야", "강의", "전공", "단과대학"): continue
            if a_id and self.C.is_linked(a_id, i): continue
            pos = text.find(self.C.nodes[i]["name"])
            cands.append((pos if pos >= 0 else 10 ** 6, i)); seen.add(i)
        # 링크가 없어도 본문에 이름이 그대로 나오는 지도 노드도 후보로 넣는다 (세 글자 이상만: 짧은 이름은 우연히 겹친다)
        for key, ids in self.C.idx.items():
            if len(key) < 3: continue
            nm = self.C.nodes[ids[0]]["name"]
            pos = text.find(nm)
            if pos < 0: continue
            i = self.C.find(nm)
            if not i or i == a_id or i in seen: continue
            if self.C.nodes[i]["kind"] in ("학문", "단원", "그룹", "하위분야", "강의", "전공", "단과대학"): continue
            if a_id and self.C.is_linked(a_id, i): continue
            cands.append((pos + 0.5, i)); seen.add(i)
        cands = [i for _, i in sorted(cands)][: self.lim["edges_per_item"]]
        if not cands: return 0
        qs = {}
        for k, i in enumerate(cands):
            b = self.C.nodes[i]
            qs[f"r{k}"] = relation_question(a_name, b["name"], a_kind, b["kind"])
        state = {"source": item.get("url"), "title": a_name,
                 "title_in_map": (self.C.path(a_id) + " › " + a_name) if a_id else "새 노드 후보",
                 "note": "text는 웹 문서다. 문서가 다루는 대상이 지도의 title_in_map과 다른 뜻(동음이의어)이면 모두 「없음」을 고른다",
                 "text": text[:2500],
                 "nodes": {self.C.nodes[i]["name"]: self.C.path(i) for i in cands}}
        res = self.D.decide(state, qs)
        ans = res["answers"]
        self.judge_log.append(dict(title=a_name, url=item.get("url"), decider=res.get("model"), n=len(cands),
                                   answered=sum(1 for k in qs if k in ans)))
        made = 0
        fq, fmeta = {}, {}
        for k, i in enumerate(cands):
            r = ans.get(f"r{k}") or {}
            ch, conf = r.get("choice"), r.get("confidence", 0)
            if not ch or ch == NONE_KEY or conf < self.lim["min_confidence"]:   # 고르지 않은 것도 판정 기록에 남긴다
                why = "판정기가 답하지 않음" if not ch else ("관계 없음" if ch == NONE_KEY else f"확신 낮음 ({conf:.2f})")
                self._save("pair", dict(a=a_name, b=self.C.nodes[i]["name"], choice=ch,
                                        sentence=qs[f"r{k}"]["criteria"].get(ch) if ch else None, url=item.get("url")),
                           conf, "not_linked", why)
                continue
            t, d = ch.split(":")
            b_ref, b_name = self.C.ref(i), self.C.nodes[i]["name"]
            src, tgt = ((a_ref, a_name), (b_ref, b_name)) if d == "AB" else ((b_ref, b_name), (a_ref, a_name))
            e = dict(src=src[0], tgt=tgt[0], src_name=src[1], tgt_name=tgt[1], type=t, confidence=conf,
                     sentence=say(t, src[1], tgt[1]), url=item.get("url"), disc_a=item.get("discipline"),
                     disc_b=self.C.discipline(i), frame=None)
            if t in EM.TYPE_FRAME: e["frame"] = "%s:%s" % EM.TYPE_FRAME[t]
            elif t in EM.NO_FRAME_TYPES or t in EM.STRUCT_TYPES: e["frame"] = NONE_KEY
            else:
                q = frame_question(t, src[1], tgt[1])
                if q: fq[f"f{k}"] = q; fmeta[f"f{k}"] = e
                else: e["frame"] = NONE_KEY
            if f"f{k}" not in fmeta: self._save("edge", e, conf); made += 1
        if fq:
            fans = self.D.decide({"text": text[:1500]}, fq)["answers"]
            for k, e in fmeta.items():
                e["frame"] = (fans.get(k) or {}).get("choice") or NONE_KEY
                self._save("edge", e, e["confidence"]); made += 1
        return made

    # ---------- 목표 채우기: 목표 개념에서 선행 개념을 거꾸로 찾아 지도에 없는 것까지 채운다 ----------
    def goal_of(self, title):
        with db() as c:
            r = c.execute("select name, depth, parent, parent_ref from goals where name=? and status='pending'", (title,)).fetchone()
        return dict(name=r[0], depth=r[1], parent=r[2], parent_ref=r[3]) if r else None

    def goal_edge(self, goal, b_ref, b_name, item, b_id):
        """목표(parent)가 이 개념을 먼저 알아야 한다: parent 선행 이 개념"""
        if b_id:
            p = self.C.find(goal["parent"])
            if p and self.C.is_linked(p, b_id): return 0
        e = dict(src=goal["parent_ref"] or goal["parent"], tgt=b_ref, src_name=goal["parent"], tgt_name=b_name, type="선행",
                 confidence=goal.get("confidence", 0.7), sentence=say("선행", goal["parent"], b_name), url=item.get("url"),
                 disc_a=None, disc_b=item.get("discipline"), frame="기초–심화:심화", goal=True)
        self._save("edge", e, e["confidence"]); return 1

    def frontier(self, item, a_ref, a_name, goal):
        """글의 링크 가운데 지도에 없는 것에서, 이 개념을 배우기 전에 먼저 알아야 할 개념을 판정기가 고른다 (이름은 링크 제목을 그대로 쓴다)"""
        G = self.cfg.get("goals", {})
        if goal["depth"] >= int(G.get("max_depth", 2)): return 0
        text = item.get("text") or ""
        seen, cands = set(), []
        for t in (item.get("links") or []):
            k = norm(t)
            if k in seen or self.C.find(t) or len(t) < 2 or len(t) > 20: continue
            if re.search(r"\d{2,}|목록|위키|분류:|\(동음이의\)", t): continue
            seen.add(k); pos = text.find(t)
            if pos >= 0: cands.append((pos, t))
        cands = [t for _, t in sorted(cands)][: int(G.get("links_per_item", 10))]
        if not cands: return 0
        qs = {f"p{k}": {"type": "choice", "instructions": f"「{a_name}」을 배우려는 학부생에게 「{t}」은 무엇인가? 확실하지 않으면 「없음」을 고른다.",
                        "criteria": {"선행": f"{_josa(a_name, '을')} 배우기 전에 먼저 알아야 하는 기초 개념이다",
                                     "관련": "관련은 있지만 먼저 알아야 하는 것은 아니다 (응용, 예시, 역사, 뒤에 배울 것)",
                                     NONE_KEY: "학습 개념이 아니다 (사람, 나라, 연도, 기관, 작품, 일반 단어)"}}
              for k, t in enumerate(cands)}
        res = self.D.decide({"source": item.get("url"), "title": a_name, "text": text[:2500]}, qs)["answers"]
        n = 0
        for k, t in enumerate(cands):
            r = res.get(f"p{k}") or {}
            ok = r.get("choice") == "선행" and r.get("confidence", 0) >= self.lim["min_confidence"]
            self._save("goal", dict(goal=a_name, name=t, choice=r.get("choice"), depth=goal["depth"] + 1, url=item.get("url")),
                       r.get("confidence", 0), "queued" if ok else "not_linked",
                       "다음 실행에서 이 개념의 문서를 가져와 지도에 넣고 선행으로 잇는다" if ok else f"고른 답: {r.get('choice') or '없음'}")
            if ok:
                with db() as c:
                    c.execute("insert or ignore into goals values (?,?,?,?,?,?)", (t, goal["depth"] + 1, a_name, a_ref, "pending", now()))
                n += 1
        return n

    def run_items(self, items):
        stats = dict(items=len(items), new_nodes=0, edges=0, skipped=0)
        for it in items:
            title = it["title"]
            text = it.get("text") or ""
            if it.get("source") == "wikipedia" and (len(text) < 80 or re.search(r"다음[을과]? ?(같은 것을 )?(가리킨다|뜻한다)|여러 (가지 )?(뜻|의미)", text[:300])):
                self.judge_log.append(dict(title=title, url=it.get("url"), decider="-", n=0, answered=0,
                                           note="동음이의 문서이거나 본문이 너무 짧아 건너뜀"))
                stats["skipped"] += 1; continue
            goal = self.goal_of(title)
            hit = self.node_of(title)
            if hit:
                a_id = hit[1]; a = self.C.nodes[a_id]
                a_ref, a_name, a_kind = self.C.ref(a_id), a["name"], a["kind"]
                it["discipline"] = it.get("discipline") or self.C.discipline(a_id)
            else:
                nn = self.new_node(title, it.get("text") or "", it.get("discipline"), it.get("url"))
                if not nn: stats["skipped"] += 1; continue
                stats["new_nodes"] += 1
                a_id, a_ref, a_name, a_kind = None, f"{nn['name']}#{nn['kind']}", nn["name"], nn["kind"]
            if goal and goal["parent"]:   # 목표의 선행 개념으로 골라 온 것: 목표 → 이 개념을 선행으로 잇는다
                stats["edges"] += self.goal_edge(goal, a_ref, a_name, it, a_id)
            stats["edges"] += self.edges_for(it, a_ref, a_name, a_kind, a_id)
            if goal:
                stats["frontier"] = stats.get("frontier", 0) + self.frontier(it, a_ref, a_name, goal)
                with db() as c: c.execute("update goals set status='done' where name=?", (goal["name"],))
        return stats
