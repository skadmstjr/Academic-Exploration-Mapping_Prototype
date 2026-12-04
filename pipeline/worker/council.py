"""에이전트 카운실: 내 PC에 로그인된 CLI 여러 개가 간선 후보를 두고 토론해 타당성을 검증한다.
1라운드: 위원마다 따로 판정한다 (통과·수정·기각)
2라운드: 다른 위원의 판정과 이유를 이름 없이 보고 최종 판정을 낸다
모으기: 코드가 표를 센다. 통과 2표 이상이고 기각이 없으면 통과, 기각 2표 이상이면 기각,
        같은 고침을 2명 이상 내면 고쳐서 다시 검사, 그 밖에는 사람이 본다.
통과해도 상태는 후보로 남는다. 확정은 사람이 한다."""
import json, os, shutil, urllib.request
from concurrent.futures import ThreadPoolExecutor
from .common import PIPE, extract_json
from .decide import run_cli
from .check import load, set_status

ROLES = {
    "제안자": "이 간선이 맞다고 볼 근거를 찾되, 근거를 댈 수 없으면 솔직히 수정이나 기각을 낸다.",
    "반론자": "이 간선의 약점을 찾는다. 같은 개념의 남용, 방향 반대, 위아래 관계를 연관으로 또 이은 것, 틀의 오판, 이름만 같은 동음이의어를 특히 본다.",
    "전공자": "그 학문을 학부에서 가르치는 사람으로서, 표준 교재에 비추어 이 관계가 학습자에게 맞는 설명인지 본다.",
}
LETTER = "ABCDEFG"


def agents(cfg):
    """깔려 있는 CLI만 위원이 된다. 한 CLI가 여러 역할을 맡지 않는다 (서로 다른 모델끼리 토론해야 의미가 있다)"""
    out = []
    for a in cfg["council"]["agents"]:
        if a.get("api") == "gemini":   # Gemini CLI 개인 로그인은 막혀서 API 키로 부른다 (Google AI Studio 무료 키)
            if os.environ.get("GEMINI_API_KEY"): out.append(dict(a))
            continue
        exe = shutil.which(a["cmd"][0])
        if exe: out.append(dict(a, cmd=[exe] + a["cmd"][1:]))
    if not out and cfg["council"].get("allow_mock"):
        out = [dict(name=f"mock{i}", role=r, mock=True) for i, r in enumerate(ROLES)]
    need = cfg["council"].get("min_agents", 2)
    if len(out) < need:
        missing = [a["name"] for a in cfg["council"]["agents"] if a not in out and a["name"] not in [o["name"] for o in out]]
        raise RuntimeError(f"카운실 위원이 {len(out)}명뿐이다. 최소 {need}명 필요. 설치·로그인이 안 된 CLI: {', '.join(missing)}")
    return out


def rules():
    return (PIPE / "worker" / "rules.md").read_text(encoding="utf-8")


def case_text(cases):
    lines = []
    for pid, e in cases:
        lines.append(json.dumps(dict(id=pid, 간선=f"{e['src_name']} → {e['tgt_name']}", 종류=e["type"], 읽기=e["sentence"],
                                     틀=e.get("frame"), 학문=f"{e.get('disc_a')} / {e.get('disc_b')}",
                                     판정기_확신=round(e.get("confidence", 0), 2), 출처=e.get("url"), 경고=e.get("_warn")),
                                ensure_ascii=False))
    return "\n".join(lines)


FORMAT = ('JSON 배열 하나만 출력한다. 항목마다 {"id": 번호, "verdict": "통과"|"수정"|"기각", '
          '"type": 고친 종류(수정일 때만), "direction": "그대로"|"반대"(수정일 때만), "frame": "틀:출발역할" 또는 "없음"(수정일 때만), '
          '"reason": 한두 문장}')


def prompt_round1(role, cases):
    return (f"너는 학문탐색 지도 카운실의 {role}다. {ROLES[role]}\n\n아래 규칙으로 간선 후보를 하나씩 판정한다.\n\n{rules()}\n\n"
            f"후보:\n{case_text(cases)}\n\n{FORMAT}")


def prompt_round2(role, cases, mine, others):
    o = "\n".join(f"위원 {LETTER[k]}: {json.dumps(v, ensure_ascii=False)}" for k, v in enumerate(others))
    return (f"너는 학문탐색 지도 카운실의 {role}다. {ROLES[role]}\n\n규칙:\n{rules()}\n\n후보:\n{case_text(cases)}\n\n"
            f"너의 1라운드 판정:\n{json.dumps(mine, ensure_ascii=False)}\n\n다른 위원의 1라운드 판정:\n{o}\n\n"
            f"다른 위원의 이유를 따져 보고 최종 판정을 낸다. 설득되었으면 바꾸고, 아니면 이유를 더 분명히 한다.\n{FORMAT}")


def ask(agent, prompt, ids):
    if agent.get("mock"):
        return [dict(id=i, verdict="통과", reason="시험용 응답") for i in ids]
    if agent.get("api") == "gemini":
        out = gemini_api(agent, prompt)
    else:
        out = run_cli(agent["cmd"], prompt, agent.get("json_field"), timeout=agent.get("timeout", 900))
    res = extract_json(out)
    if isinstance(res, dict): res = res.get("verdicts") or res.get("results") or [res]
    got = []
    for r in res or []:
        if not isinstance(r, dict): continue
        try: r["id"] = int(str(r.get("id")).strip("[] #"))   # "4", "[4]"처럼 와도 4로 맞춘다
        except ValueError: continue
        if r["id"] in ids: got.append(r)
    if not got:
        raise RuntimeError("답은 왔지만 판정을 읽지 못함: " + " ".join(str(out or "(빈 답)").split())[:300])
    return got


def tally(cfg, final, e):
    vs = [v for v in final if v]
    n_pass = sum(v["verdict"] == "통과" for v in vs)
    n_rej = sum(v["verdict"] == "기각" for v in vs)
    fixes = [(v.get("type") or e["type"], v.get("direction", "그대로"), v.get("frame") or e.get("frame")) for v in vs if v["verdict"] == "수정"]
    need = min(cfg["council"]["majority"], len(vs)) if vs else cfg["council"]["majority"]
    if n_rej >= need: return "council_reject", None
    if n_pass >= need and n_rej == 0: return "council_pass", None
    for f in set(fixes):
        if fixes.count(f) >= need: return "council_fix", f
    return "needs_human", None


def run_council(cfg, run):
    A = agents(cfg)
    rows = [(pid, p) for pid, k, p in load(run, ("checked",)) if k == "edge"]
    with __import__("sqlite3").connect(PIPE / "state" / "state.db") as c:
        warn = {r[0]: r[1] for r in c.execute("select id, reason from proposals where run=?", (run,))}
    for pid, e in rows: e["_warn"] = warn.get(pid)
    B = cfg["council"]["batch"]
    stats = dict(agents=[f"{a['name']}({a['role']})" for a in A], cases=len(rows))
    transcript = []
    for s in range(0, len(rows), B):
        cases = rows[s:s + B]; ids = [pid for pid, _ in cases]
        ERR.clear()
        with ThreadPoolExecutor(len(A)) as ex:
            r1 = list(ex.map(lambda a: _safe(ask, a, prompt_round1(a["role"], cases), ids), A))
        transcript.append(dict(cases=[(pid, f"{e['src_name']} → {e['tgt_name']} ({e['type']})") for pid, e in cases],
                               rounds=[[dict(agent=A[k]["name"], role=A[k]["role"], answer=r1[k], error=ERR.get(A[k]["name"])) for k in range(len(A))]]))
        r2 = r1
        for _ in range(cfg["council"]["rounds"] - 1):
            prev = r2
            ERR.clear()
            with ThreadPoolExecutor(len(A)) as ex:
                r2 = list(ex.map(lambda k: _safe(ask, A[k], prompt_round2(A[k]["role"], cases, prev[k], [prev[j] for j in range(len(A)) if j != k]), ids) or prev[k], range(len(A))))
            transcript[-1]["rounds"].append([dict(agent=A[k]["name"], role=A[k]["role"], answer=r2[k], error=ERR.get(A[k]["name"])) for k in range(len(A))])
        for pid, e in cases:
            final = [next((v for v in r if v.get("id") == pid), None) for r in r2]
            status, fix = tally(cfg, final, e)
            votes = [dict(agent=A[k]["name"], role=A[k]["role"], **(final[k] or {"verdict": "응답 없음"})) for k in range(len(A))]
            e.pop("_warn", None)
            e["votes"] = votes
            if fix:
                t, d, fr = fix
                if d == "반대": e["src"], e["tgt"], e["src_name"], e["tgt_name"] = e["tgt"], e["src"], e["tgt_name"], e["src_name"]
                e["type"], e["frame"] = t, fr
            summ = " / ".join(f"{v['role']} {v['verdict']}" for v in votes)
            set_status(pid, status, summ, e)
            stats[status] = stats.get(status, 0) + 1
    write_transcript(run, A, transcript)
    return stats


def write_transcript(run, A, transcript):
    """토론 전체를 사람이 읽는 글로 남긴다: pipeline/out/council_<실행>.md"""
    out = PIPE / "out"; out.mkdir(parents=True, exist_ok=True)
    L = [f"# 카운실 토론 기록 {run}", "", "위원: " + ", ".join(f"{a['role']} {a['name']}" for a in A), ""]
    for bi, b in enumerate(transcript, 1):
        names = {pid: label for pid, label in b["cases"]}
        L += [f"## 묶음 {bi}", ""] + [f"- [{pid}] {label}" for pid, label in b["cases"]] + [""]
        for ri, rnd in enumerate(b["rounds"], 1):
            L += [f"### {ri}라운드" + (" (다른 위원의 판정을 보고 다시 낸 최종 판정)" if ri > 1 else " (각자 따로)"), ""]
            for pid in names:
                L.append(f"**[{pid}] {names[pid]}**")
                for m in rnd:
                    v = next((x for x in (m["answer"] or []) if x.get("id") == pid), None)
                    if not v:
                        why = m.get("error")
                        L.append(f"- {m['role']}({m['agent']}): 응답 없음" + (f" (이유: {why})" if why else "")); continue
                    fix = "" if v.get("verdict") != "수정" else f" → 종류 {v.get('type')}, 방향 {v.get('direction')}, 틀 {v.get('frame')}"
                    L.append(f"- {m['role']}({m['agent']}): **{v.get('verdict')}**{fix} — {v.get('reason', '')}")
                L.append("")
    (out / f"council_{run}.md").write_text("\n".join(L) + "\n", encoding="utf-8")


def gemini_api(agent, prompt):
    """Gemini API. 붐벼서 503·429가 나면 잠깐 쉬었다 다시, 그래도 안 되면 다음 모델로"""
    import time, urllib.error
    models = agent.get("model", "gemini-flash-latest")
    models = models if isinstance(models, list) else [models]
    body = json.dumps({"contents": [{"parts": [{"text": prompt}]}]}).encode("utf-8")
    last = None
    for m in models:
        for wait in (0, 5, 20, 60):
            time.sleep(wait)
            req = urllib.request.Request(f"https://generativelanguage.googleapis.com/v1beta/models/{m}:generateContent",
                                         data=body, method="POST",
                                         headers={"x-goog-api-key": os.environ["GEMINI_API_KEY"], "Content-Type": "application/json"})
            try:
                with urllib.request.urlopen(req, timeout=300) as r:
                    res = json.loads(r.read().decode("utf-8"))
                return "".join(p.get("text", "") for p in res["candidates"][0]["content"]["parts"])
            except urllib.error.HTTPError as e:
                body_txt = e.read().decode("utf-8", "replace")
                last = f"{m} {e.code}: " + " ".join(body_txt.split())[:160]
                if e.code == 429 and ("PerDay" in body_txt or "limit: 0" in body_txt):
                    last = f"{m}: 오늘 무료 사용량을 다 썼다 (태평양 시간 자정, 한국 오후 4~5시에 다시 찬다)"
                    break   # 하루 한도는 기다려도 안 풀리니 다음 모델로
                if e.code not in (429, 500, 503): break   # 키·모델 이름 오류는 다시 해도 같다
    raise RuntimeError("Gemini API 실패: " + str(last))


ERR = {}   # 위원별 마지막 오류 (토론 기록에 이유로 남긴다)


def _safe(fn, agent, *a):
    try: return fn(agent, *a)
    except Exception as ex:
        msg = " ".join(str(ex).split())[:300]
        print("카운실 위원 오류:", agent.get("name"), msg)
        ERR[agent.get("name")] = msg
        try:
            with open(PIPE / "state" / "worker.log", "a", encoding="utf-8") as f:
                f.write(f"\n--- 카운실 {agent.get('name')}: {msg}\n")
        except Exception: pass
        return []
