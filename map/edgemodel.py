"""간선 체계: 가족 · 종류 · 역할 틀 · 근거 네 층 (설계 문서 「학문탐색 지도 간선 체계 설계」)
- TYPES: 2층 종류 19개. 가족(1층)과 논리 성질을 종류에 한 번만 적는다.
- FRAMES: 3층 역할 틀. 간선마다 여러 개 붙고, 붙일 때 출발 쪽 역할을 함께 적는다.
- migrate(): 예전 22종류 간선을 새 종류로 옮긴다 (이름 바꾸기, 방향 뒤집기, 틀 자동 부착, 중복 합치기).
- check(): 8절 자동 검사 9개. 1~5번은 어기면 빌드를 멈추고, 6~9번은 경고로 모은다.
"""
import uuid
from collections import defaultdict

FAMILIES = ["동의", "계층", "연관"]
GROUPS = ["순서", "논증", "쓰임", "개념적", "사건"]     # 연관 가족 안의 묶음 (UMLS 의미망의 다섯 묶음을 따름)
LADDER = {"단과대학", "전공", "학문", "하위분야", "강의", "단원", "그룹", "개념", "방법", "문제"}
CONCEPT = {"개념", "방법", "문제", "그룹"}
ANY = None

# name, 가족, 묶음, 방향(출발 → 도착), 이행(O·X·△), 대칭, 출발 노드 종류, 도착 노드 종류, 보조(기본으로 숨김), 뜻, 근거
T = [
    ("같은 개념", "동의", None, "없음", "O", True, ANY, ANY, False,
     "다른 교재나 다른 학문에서 같은 것을 가리키는 두 노드를 잇습니다. 학습 경로가 학문 사이를 건너갈 때 씁니다.", "SKOS exactMatch"),
    ("구성원", "계층", None, "아래 → 위", "O", False, LADDER | {"사건", "저작"}, LADDER, False,
     "개념·사건에서 분야로, 분야에서 학문으로, 강의에서 전공으로처럼 아래 단계에서 위 단계로 겁니다. 전공 지형도의 뼈대입니다.", "ISO 25964 전체–부분, Winston 구성원–집합"),
    ("종류", "계층", None, "하위 → 상위", "O", False, CONCEPT, CONCEPT, False,
     "힙 → 트리처럼 좁은 개념에서 그것을 한 종류로 품는 넓은 개념으로 겁니다.", "ISO 25964 종류 관계, WordNet 상하위어"),
    ("사례", "계층", None, "사례 → 종류", "X", False, {"사건", "저작", "인물"}, CONCEPT, False,
     "개별 사건이나 저작에서 그것이 속하는 종류로 겁니다.", "ISO 25964 사례 관계"),
    ("선행", "연관", "순서", "뒤에 배울 것 → 먼저 배울 것", "O", False, ANY, ANY, False,
     "뒤에 배울 것에서 먼저 알아야 할 것으로 겁니다. 학습 경로가 따라갑니다.", "지식 공간 이론의 추측 관계"),
    ("교재 순서", "연관", "순서", "뒤 → 앞", "O", False, ANY, ANY, False,
     "교재 목차에서 앞에 나올 뿐인 순서입니다. 학습 경로는 고를 때만 따라갑니다.", "세미나 결정"),
    ("원인", "연관", "순서", "결과 → 원인", "△", False, ANY, ANY, False,
     "결과에서 원인으로 겁니다. 「앞쪽은 뒤쪽 때문이다」로 읽습니다.", "UMLS 「일으킨다」"),
    ("지지", "연관", "논증", "주장 → 근거", "X", False, ANY, ANY, False,
     "주장에서 그것을 뒷받침하는 근거로 겁니다.", "AIF 추론, Toulmin 자료–주장"),
    ("반박", "연관", "논증", "반박하는 쪽 → 대상", "X", False, ANY, ANY, False,
     "반박하는 쪽에서 반박당하는 쪽으로 겁니다.", "AIF 충돌, Dung 공격 관계"),
    ("발전", "연관", "논증", "새 이론 → 이전 이론", "△", False, ANY, ANY, False,
     "새 이론에서 그것이 이어받아 넓힌 이전 이론으로 겁니다.", "CiTO 「확장한다」"),
    ("사용", "연관", "쓰임", "쓰는 쪽 → 쓰이는 쪽", "X", False, ANY, ANY, False,
     "어떤 개념이나 방법을 쓰는 쪽에서 쓰이는 쪽으로 겁니다.", "CiTO 「방법을 쓴다」"),
    ("응용", "연관", "쓰임", "응용 → 원리", "X", False, ANY, ANY, False,
     "원리를 다른 영역에 적용한 쪽에서 그 원리로 겁니다. 학문 간 위계를 모을 때 씁니다.", "UMLS 기능적 관계"),
    ("구현", "연관", "쓰임", "구현물 → 이론·설계", "X", False, ANY, ANY, False,
     "이론이나 설계를 실제로 만든 쪽에서 그 이론으로 겁니다.", "세미나 컴퓨터공학 설계"),
    ("대립", "연관", "개념적", "없음", "X", True, ANY, ANY, False,
     "서로 맞서는 두 개념을 잇습니다.", "WordNet 반의 관계"),
    ("유사", "연관", "개념적", "없음", "X", True, ANY, ANY, False,
     "같지는 않지만 함께 떠올리면 이해가 쉬운 두 개념을 잇습니다.", "SKOS related"),
    ("인물", "연관", "사건", "개념·사건 → 인물", "X", False, ANY, {"인물"}, True,
     "개념이나 사건에서 그것을 만든 인물로 겁니다.", "CIDOC CRM 「수행자」"),
    ("장소", "연관", "사건", "개념·사건 → 장소·시대", "X", False, ANY, {"공간", "시대"}, True,
     "인물이나 사건에서 장소로, 학문에서 그 학문이 쓰는 시대 구분으로 겁니다.", "CIDOC CRM 「~에서 일어났다」"),
    ("영향", "연관", "사건", "영향받은 쪽 → 준 쪽", "X", False, ANY, ANY, False,
     "영향을 받은 쪽에서 영향을 준 쪽으로 겁니다.", "CIDOC CRM 「영향을 받았다」"),
    ("다룬다", "연관", "사건", "강의·전공 → 내용", "X", False, {"강의", "전공"}, ANY, False,
     "강의에서 그 강의가 다루는 분야·개념으로, 전공에서 그 전공이 다루는 학문으로 겁니다.", "서울대 교과과정"),
]
TYPES = {t[0]: dict(name=t[0], family=t[1], grp=t[2], direction=t[3], transitive=t[4], symmetric=t[5],
                    source_kinds=sorted(t[6]) if t[6] else None, target_kinds=sorted(t[7]) if t[7] else None,
                    meta=t[8], description=t[9], basis=t[10], ord=i) for i, t in enumerate(T)}

# 3층 역할 틀: 이름, 역할 둘, 기본 출발 역할, 어울리는 종류, 주로 쓰는 학문, 근거
F = [
    ("문제–해결", ("문제", "해결"), "해결", ["사용", "응용", "선행"], ["컴퓨터공학", "공학", "수학"], "Hoey(1983) 상황–문제–반응–평가"),
    ("해결–평가", ("해결", "평가"), "평가", ["지지", "반박"], ["컴퓨터공학", "공학", "수학"], "Hoey(1983)"),
    ("주장–근거", ("주장", "근거"), "주장", ["지지"], ["철학", "정치외교학"], "Toulmin(1958) 주장·자료"),
    ("주장–반론", ("주장", "반론"), "반론", ["반박"], ["철학", "정치외교학"], "Toulmin(1958) 반박, AIF 충돌"),
    ("원인–결과", ("원인", "결과"), "결과", ["원인"], ["역사학", "사회과학", "지구과학"], "UMLS 「일으킨다」"),
    ("개입–결과", ("개입", "결과"), "결과", ["원인"], ["체육학", "교육학", "의학"], "세미나 체육학 분석"),
    ("사료–해석", ("사료", "해석"), "해석", ["지지"], ["역사학", "고고학"], "세미나 사학 분석"),
    ("이론–구현", ("이론", "구현"), "구현", ["구현"], ["컴퓨터공학", "공학"], "세미나 컴퓨터공학 분석"),
    ("가설–검증", ("가설", "검증"), "가설", ["지지", "반박"], ["자연과학", "심리학"], "세미나 제안 (근거 보강 필요)"),
    # 2026-12-02 추가: 간선의 대부분(선행·응용·사용·영향·발전)이 위 아홉 틀에 들지 않아 넓혔다
    ("원리–응용", ("원리", "응용"), "응용", ["응용", "사용", "선행"], ["공학", "농·생명", "의약"], "UMLS 기능적 관계, 프라스카티 매뉴얼의 기초·응용 연구 구분"),
    ("전제–결론", ("전제", "결론"), "결론", ["선행", "교재 순서", "사용"], ["수학", "통계학", "철학"], "Toulmin 자료–주장, 수학의 정의–정리 구조"),
    ("원리–현상", ("원리", "현상"), "현상", ["선행", "사용"], ["자연과학"], "Hempel–Oppenheim 연역–법칙적 설명"),
    ("선구–후속", ("선구", "후속"), "후속", ["영향", "발전", "선행"], ["인문학", "사회과학", "예술"], "CIDOC CRM 「영향을 받았다」, CiTO 「확장한다」"),
    ("기초–심화", ("기초", "심화"), "심화", ["선행", "교재 순서"], ["모든 학문"], "Ausubel 점진적 분화, Reigeluth 정교화 이론"),
]
FRAMES = {f[0]: dict(name=f[0], role_a=f[1][0], role_b=f[1][1], default_source_role=f[2], fit_types=f[3], disciplines=f[4], basis=f[5], ord=i)
          for i, f in enumerate(F)}
# 학문 이름 대신 쓴 묶음 이름 → 단과대학
DISC_GROUPS = {"공학": "공과대학", "자연과학": "자연과학대학", "사회과학": "사회과학대학", "인문학": "인문대학",
               "농·생명": "농업생명과학대학", "의약": ["의과대학", "약학대학", "수의과대학", "간호대학"], "예술": ["미술대학", "음악대학"], "모든 학문": "*"}

# 예전 종류 → (새 종류, 뒤집기, 자동 틀 [(틀, 출발 역할)])
OLD = {
    "상위": ("구성원", False, []), "학문": ("구성원", False, []), "선행": ("선행", False, []),
    "배운다": ("다룬다", True, []), "전공 학문": ("다룬다", False, []),
    "인물": ("인물", False, []), "공간": ("장소", False, []), "시대 구분": ("장소", True, []),
    "같은 개념": ("같은 개념", False, []), "사용한다": ("사용", False, []),
    "반박한다": ("반박", False, [("주장–반론", "반론")]),
    "발전시킨다": ("발전", False, []), "계승한다": ("발전", False, []),
    "대립": ("대립", False, []), "영향": ("영향", False, []),
    "원인이 된다": ("원인", True, [("원인–결과", "결과")]), "유발한다": ("원인", True, [("원인–결과", "결과")]),
    "특수한 경우다": ("종류", False, []), "일반화한다": ("종류", True, []),
    "해결한다": ("사용", False, [("문제–해결", "해결")]),
    "구현한다": ("구현", False, [("이론–구현", "구현")]),
    "논증": ("지지", True, [("주장–근거", "주장")]),
    "인접쌍이다": ("유사", False, []),
    "정의에 쓰인다": ("선행", True, []), "증명에 쓰인다": ("선행", True, []),
}
NS = uuid.UUID("6f1c2a3e-0000-4000-8000-000000000002")


def known(t): return t in TYPES or t in OLD


def parse_frames(s, etype):
    """스펙 표기 '틀:출발역할+틀2' → [(틀, 출발 역할)]. 역할을 빼면 틀의 기본 출발 역할을 쓴다."""
    out = []
    for part in [x for x in (s or "").split("+") if x.strip()]:
        name, _, role = part.strip().partition(":")
        if name not in FRAMES: raise SystemExit(f"없는 역할 틀: {name}")
        out.append((name, role or FRAMES[name]["default_source_role"]))
    return out


def migrate(edges, kind_of, today):
    """edges: build.py가 모은 간선(예전 이름 또는 새 이름). 새 체계 간선 목록을 돌려준다."""
    out, at = [], {}
    for e in edges:
        t = e["type"]
        if t in OLD: nt, flip, auto = OLD[t]   # 새 이름과 같은 예전 이름(선행·인물·대립·영향·같은 개념)은 그대로 옮겨진다
        elif t in TYPES: nt, flip, auto = t, False, []
        else: raise SystemExit("알 수 없는 간선 종류: " + t)
        if t == "선행" and e.get("basis") == "교재순서": nt = "교재 순서"
        if t == "계승한다" and kind_of[e["source_id"]] == "인물" and kind_of[e["target_id"]] == "인물": nt = "영향"   # 사제·계승 관계는 인물 사이 영향으로
        s, g = (e["target_id"], e["source_id"]) if flip else (e["source_id"], e["target_id"])
        frames = [(f, r) for f, r in e.get("frames", [])]
        # 예전 간선에 붙어 있던 틀 역할은 방향을 뒤집었으면 그대로 둔다 (역할은 노드에 따라가므로 출발 역할이 바뀐다)
        frames = auto + [(f, r if not flip else other_role(f, r)) for f, r in frames]
        if TYPES[nt]["symmetric"] and s > g: s, g = g, s
        key = (s, g, nt)
        if key in at:   # 같은 쌍·같은 종류로 합쳐지는 간선 (예: 해결한다 + 사용한다)
            x = at[key]
            x["label"] = x["label"] or e.get("label")
            for fr in frames:
                if fr not in x["_frames"]: x["_frames"].append(fr)
            x["merged_from"].append(t)
            continue
        x = dict(id=str(uuid.uuid5(NS, "|".join(key))), source_id=s, target_id=g, type=nt, label=e.get("label"),
                 grade=e.get("grade", "권장"), status=e.get("status", "후보"),
                 evidence=e.get("evidence"), author=e.get("author") or "자동 생성", updated_on=today,
                 secondary=(t == "학문"), frameless=False, merged_from=[t], _frames=list(dict.fromkeys(frames)))
        at[key] = x; out.append(x)
    # 예전 「학문」 간선은 다른 소속이 이미 있을 때만 보조 소속이다. 소속이 그것뿐이면 주 소속이 된다
    has_main = {x["source_id"] for x in out if x["type"] == "구성원" and not x["secondary"]}
    for x in out:
        if x["secondary"] and x["source_id"] not in has_main: x["secondary"] = False; has_main.add(x["source_id"])
    out.sort(key=lambda x: x["secondary"])   # 보조 소속은 뒤로: 보기들은 첫 구성원 간선을 주 소속으로 쓴다
    edge_frames = []
    for x in out:
        fr = x.pop("_frames")
        edge_frames += [dict(edge_id=x["id"], frame=f, source_role=r) for f, r in fr]
        x["frames"] = [[f, r] for f, r in fr]   # 화면용 사본. DB에서는 edge_frames 표가 원본이다
        if len(x["merged_from"]) < 2: x.pop("merged_from")   # 두 예전 간선이 하나로 합쳐진 경우만 남긴다
    return out, edge_frames


# 종류만으로 틀이 정해지는 간선 (links/30_judge.py에 개별 판정이 없을 때)
TYPE_FRAME = {"영향": ("선구–후속", "후속"), "발전": ("선구–후속", "후속"), "응용": ("원리–응용", "응용")}
NO_FRAME_TYPES = {"같은 개념", "유사", "대립", "종류", "사례"}   # 대칭이거나 계층이라 종류 자체가 장면이다
STRUCT_TYPES = {"구성원", "다룬다", "인물", "장소"}               # 소속·메타데이터: 틀을 판정하지 않는다


def other_role(f, r):
    fr = FRAMES[f]; return fr["role_b"] if r == fr["role_a"] else fr["role_a"]


def check(edges, edge_frames, nodes, depth):
    """8절 자동 검사. 1~5번 위반은 SystemExit, 6~9번은 경고 목록을 돌려준다."""
    byid = {n["id"]: n for n in nodes}; nm = lambda i: byid[i]["name"]
    errs, warn = defaultdict(list), defaultdict(list)
    # 1. 이행이면서 비대칭인 종류에는 순환이 없다 (종류마다 따로)
    for t in [k for k, v in TYPES.items() if v["transitive"] == "O" and not v["symmetric"]]:
        out = defaultdict(list)
        for e in edges:
            if e["type"] == t: out[e["source_id"]].append(e["target_id"])
        state = {}
        def dfs(u, stack):
            state[u] = 1
            for v in out[u]:
                if state.get(v) == 1: errs["1 순환"].append(f"{t}: " + " → ".join(nm(x) for x in stack + [v])); continue
                if not state.get(v): dfs(v, stack + [v])
            state[u] = 2
        for u in list(out):
            if not state.get(u): dfs(u, [u])
    # 2. 비대칭 종류에서 A→B와 B→A를 함께 두지 않는다
    seen = {(e["source_id"], e["target_id"], e["type"]) for e in edges}
    for e in edges:
        if not TYPES[e["type"]]["symmetric"] and (e["target_id"], e["source_id"], e["type"]) in seen and e["source_id"] < e["target_id"]:
            errs["2 역방향"].append(f"{e['type']}: {nm(e['source_id'])} ↔ {nm(e['target_id'])}")
    # 3. 같은 쌍에 계층과 연관(동의 포함)을 함께 걸지 않는다. 계층을 이어 따라간 쌍도 포함한다
    up = defaultdict(set)
    for e in edges:
        if TYPES[e["type"]]["family"] == "계층": up[e["source_id"]].add(e["target_id"])
    anc_cache = {}
    def anc(u):
        if u in anc_cache: return anc_cache[u]
        anc_cache[u] = set(); res = set()
        for v in up[u]: res |= {v} | anc(v)
        anc_cache[u] = res; return res
    for e in edges:
        if TYPES[e["type"]]["family"] == "계층" or e["type"] in ("다룬다",): continue
        a, b = e["source_id"], e["target_id"]
        if b in anc(a) or a in anc(b): errs["3 계층과 연관 겹침"].append(f"{e['type']}: {nm(a)} – {nm(b)}")
    # 4. 구성원은 아래 단계에서 위 단계로만
    for e in edges:
        if e["type"] != "구성원": continue
        ds, dt = depth.get(byid[e["source_id"]]["kind"]), depth.get(byid[e["target_id"]]["kind"])
        if ds and dt and ds <= dt: errs["4 단계 역행"].append(f"{nm(e['source_id'])} → {nm(e['target_id'])}")
    # 5. 종류마다 양 끝 노드 종류
    for e in edges:
        t = TYPES[e["type"]]; ks, kt = byid[e["source_id"]]["kind"], byid[e["target_id"]]["kind"]
        if (t["source_kinds"] and ks not in t["source_kinds"]) or (t["target_kinds"] and kt not in t["target_kinds"]):
            errs["5 끝점 종류"].append(f"{e['type']}: {nm(e['source_id'])}({ks}) → {nm(e['target_id'])}({kt})")
    # 6. 대칭 종류는 한 쌍에 한 번만 (migrate가 합치므로 남으면 경고)
    pairs = defaultdict(int)
    for e in edges:
        if TYPES[e["type"]]["symmetric"]: pairs[(frozenset((e["source_id"], e["target_id"])), e["type"])] += 1
    warn["6 대칭 중복"] = [f"{t}: " + " – ".join(nm(x) for x in p) for (p, t), c in pairs.items() if c > 1]
    # 7. 같은 개념은 묶음으로 닫힌다
    nb = defaultdict(set)
    for e in edges:
        if e["type"] == "같은 개념": nb[e["source_id"]].add(e["target_id"]); nb[e["target_id"]].add(e["source_id"])
    done = set()
    for u in nb:
        if u in done: continue
        comp, st = set(), [u]
        while st:
            x = st.pop()
            if x in comp: continue
            comp.add(x); st += nb[x]
        done |= comp
        miss = sum(1 for a in comp for b in comp if a < b and b not in nb[a])
        if miss: warn["7 같은 개념 묶음이 닫히지 않음"].append(f"{', '.join(sorted(nm(x) for x in comp))} (빠진 쌍 {miss})")
    # 8. 역할 이름은 틀에 정의된 것이고, 틀과 어울리는 종류에 붙어 있다
    et = {e["id"]: e for e in edges}
    for ef in edge_frames:
        f, e = FRAMES[ef["frame"]], et[ef["edge_id"]]
        if ef["source_role"] not in (f["role_a"], f["role_b"]): warn["8 틀 역할"].append(f"{ef['frame']}에 없는 역할 {ef['source_role']}: {nm(e['source_id'])} → {nm(e['target_id'])}")
        if e["type"] not in f["fit_types"]: warn["8 틀 역할"].append(f"{ef['frame']}가 {e['type']}에 붙음: {nm(e['source_id'])} → {nm(e['target_id'])}")
    # 10. 관계 간선은 모두 틀이 판정되어 있다 (틀이 있거나, 틀 없음으로 기록)
    warn["10 틀 미판정"] = [f"{e['type']}: {nm(e['source_id'])} → {nm(e['target_id'])}" for e in edges
                          if e["type"] not in STRUCT_TYPES and not e["frames"] and not e.get("frameless")]
    # 9. 확정 간선에는 출처가 있다
    warn["9 출처 없는 확정 간선"] = [f"{e['type']}: {nm(e['source_id'])} → {nm(e['target_id'])}" for e in edges if e["status"] == "확정" and not e.get("evidence")]
    return errs, warn
