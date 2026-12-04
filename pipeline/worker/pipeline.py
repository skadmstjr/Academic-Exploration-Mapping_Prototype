"""단계 묶음: 모으기 → 후보 만들기 → 검사 → 카운실 → 정리 → 보고서"""
import json, re, sys, time
from .common import MAP, OUT, db, now, load_config
from .catalog import Catalog, build_map
from .decide import Decider, Budget
from .propose import Proposer, REL, say
from .check import check_run, load, set_status, write_file, links_path
from .council import run_council


def ingest(run, items):
    with db() as c:
        for it in items:
            c.execute("insert into items (run, source, url, title, text, links, seed, discipline, created) values (?,?,?,?,?,?,?,?,?)",
                      (run, it.get("source"), it.get("url"), it.get("title"), (it.get("text") or "")[:6000],
                       json.dumps(it.get("links") or [], ensure_ascii=False), it.get("seed"), it.get("discipline"), now()))
    return dict(ingested=len(items))


def items_of(run):
    with db() as c:
        rows = c.execute("select * from items where run=?", (run,)).fetchall()
    out, seen = [], set()
    for r in rows:   # 같은 제목은 한 번만 (여러 출처를 합친다)
        d = dict(r); d["links"] = json.loads(d["links"] or "[]")
        if d["title"] in seen:
            prev = next(x for x in out if x["title"] == d["title"])
            prev["links"] += d["links"]; prev["text"] = (prev["text"] or "") + "\n" + (d["text"] or ""); continue
        seen.add(d["title"]); out.append(d)
    return out


def propose(cfg, run):
    D = Decider(cfg, run)
    Pr = Proposer(cfg, run, D)
    st = Pr.run_items(items_of(run))
    st["decider"] = D.name; st["decider_log"] = D.log; st["judged"] = Pr.judge_log
    return st


def finalize(cfg, run):
    """카운실을 지난 후보만 링크 파일에 남기고 다시 검사한다. 고친 후보도 이 검사를 거친다"""
    edges = load(run, ("council_pass", "council_fix"))
    used = {e["src"] for _, _, e in edges} | {e["tgt"] for _, _, e in edges}
    for pid, k, n in load(run, ("checked",)):
        if k != "node": continue
        ref = f"{n['name']}#{n['kind']}"
        set_status(pid, "node_ok" if ref in used else "needs_human", None if ref in used else "카운실을 지난 간선이 이 노드에 없다")
    for pid, k, e in edges:
        if e["type"] in REL: e["sentence"] = say(e["type"], e["src_name"], e["tgt_name"])
        with db() as c: st = c.execute("select status from proposals where id=?", (pid,)).fetchone()[0]
        vs = e.get("votes", [])
        word = "통과" if st == "council_pass" else "수정"
        e["label"] = f"자동·카운실 {word} {sum(v.get('verdict') == word for v in vs)}/{len(vs)}: {e['sentence']}"
        set_status(pid, st, None, e)
    return check_run(run, statuses=("council_pass", "council_fix", "node_ok"), ok_status="final")


def report(cfg, run):
    OUT.mkdir(parents=True, exist_ok=True)
    with db() as c:
        rows = [dict(r) for r in c.execute("select * from proposals where run=? order by kind, status", (run,))]
        spent = c.execute("select coalesce(sum(cost_krw),0) from spend").fetchone()[0]
        spent_run = c.execute("select coalesce(sum(cost_krw),0) from spend where run=?", (run,)).fetchone()[0]
    for r in rows: r["payload"] = json.loads(r["payload"])
    count = {}
    for r in rows: count[(r["kind"], r["status"])] = count.get((r["kind"], r["status"]), 0) + 1
    L = [f"# 자동 수집 {run} 검토 목록", "",
         f"Jev 비용: 이번 {spent_run:,.1f}원, 누적 {spent:,.1f}원 / 상한 {cfg['jev']['budget_krw']:,}원", "",
         "모든 노드·간선은 상태 「후보」로 들어간다. 출처를 확인한 뒤 검토·확정으로 올린다.", "", "## 개수", ""]
    L += [f"- {k} {s}: {n}" for (k, s), n in sorted(count.items())]
    if (OUT / f"council_{run}.md").exists():
        L += ["", f"토론 전체: council_{run}.md (같은 폴더)"]
    sect = [("final", "지도에 들어간 후보 (카운실 통과·고침 후 검사 통과)"), ("needs_human", "사람이 봐야 하는 것 (표가 갈림)"),
            ("council_reject", "카운실이 기각한 것"), ("check_failed", "검사에서 빠진 것"),
            ("queued", "다음 실행에서 채울 선행 개념 (목표 채우기)"), ("not_linked", "판정기가 잇지 않기로 한 쌍")]
    for st, title in sect:
        rs = [r for r in rows if r["status"] == st]
        if not rs: continue
        L += ["", f"## {title}", ""]
        for r in rs:
            p = r["payload"]
            if r["kind"] == "goal":
                L.append(f"- {p['goal']} ← {p['name']} (단계 {p['depth']}): {r.get('reason')}"); continue
            if r["kind"] == "pair":
                L.append(f"- {p['a']} — {p['b']}: {r.get('reason')}" + (f" (고른 답: {p['sentence']})" if p.get("sentence") else ""))
                continue
            if r["kind"] == "node":
                L.append(f"- 노드 **{p['name']}** ({p['kind']}, {p['discipline']}) ← {p.get('parent_ref')} · {p.get('url') or ''}")
                continue
            L.append(f"- **{p['src_name']} → {p['tgt_name']}** ({p['type']}, 틀 {p.get('frame')}) · {p['sentence']}")
            if r.get("reason"): L.append(f"  - {r['reason']}")
            for v in p.get("votes", []):
                L.append(f"  - {v['role']}({v['agent']}) {v['verdict']}: {v.get('reason', '')}")
            if p.get("url"): L.append(f"  - 출처: {p['url']}")
    path = OUT / f"review_{run}.md"
    path.write_text("\n".join(L) + "\n", encoding="utf-8")
    try: na = collect_aliases(cfg)
    except Exception as ex: na = f"실패: {ex}"
    tidy(cfg)
    return dict(report=str(path), aliases_added=na, counts={f"{k}:{s}": n for (k, s), n in count.items()}, jev_krw_run=round(spent_run, 2),
                jev_krw_total=round(spent, 2))


def collect_aliases(cfg):
    """위키백과 넘겨주기 이름을 동의어로 모아 map/links/06_aliases_wiki.py에 쓴다. 한 번에 per_run개씩, 전에 본 노드는 건너뛴다."""
    A = cfg.get("aliases", {})
    if not A.get("enabled", True): return 0
    from .catalog import Catalog, wiki_aliases
    C = Catalog()
    with db() as c: done = {r[0] for r in c.execute("select name from alias_done")}
    names = [n["name"] for n in C.nodes.values() if n["kind"] in ("개념", "방법", "문제", "사건") and n["name"] not in done]
    names = names[: int(A.get("per_run", 300))]
    got = wiki_aliases([re.sub(r" \(.+\)$", "", x) for x in names])
    added = 0
    with db() as c:
        for x in names:
            base = re.sub(r" \(.+\)$", "", x)
            if base not in got: continue   # 묻지 못한 것은 다음에 다시
            for a in got[base]:
                if a == x: continue
                added += c.execute("insert or ignore into aliases values (?,?,?,?)", (x, a, "위키백과 넘겨주기", now())).rowcount
            c.execute("insert or replace into alias_done values (?,?)", (x, now()))
        rows = c.execute("select name, group_concat(alias, ',') from aliases group by name order by name").fetchall()
    body = ['"""위키백과 넘겨주기 문서 이름을 모은 동의어 (pipeline이 쓴다). 코드가 제목을 그대로 옮겼다."""', "A = ["]
    body += [f"    {json.dumps(n + '|' + a, ensure_ascii=False)}," for n, a in rows] + ["]"]
    (MAP / "links" / "06_aliases_wiki.py").write_text("\n".join(body) + "\n", encoding="utf-8")
    return added


def tidy(cfg):
    """자동 실행이 쌓여도 용량이 늘지 않게 오래된 기록을 지운다.
    지도에 들어간 간선(map/links)은 지우지 않는다. 비어 있는 자동 파일만 지운다."""
    keep = int(cfg.get("housekeeping", {}).get("keep_runs", 30))
    for pat in ("review_*.md", "council_*.md"):
        for f in sorted(OUT.glob(pat))[:-keep]:
            f.unlink(missing_ok=True)
    for f in (MAP / "links").glob("40_auto_*.py"):
        try:
            g = {}
            exec(compile(f.read_text(encoding="utf-8"), str(f), "exec"), g)
            if not g.get("N") and not g.get("E"): f.unlink()
        except Exception: pass
    with db() as c:   # 오래된 실행의 웹 글 본문만 비운다 (제목·주소·판정 기록은 남긴다)
        runs = [r[0] for r in c.execute("select distinct run from items order by run desc")]
        for r in runs[keep:]:
            c.execute("update items set text='' where run=? and text!=''", (r,))
    try:
        c = db(); c.execute("vacuum"); c.close()
    except Exception: pass
    log = OUT.parent / "state" / "worker.log"
    if log.exists() and log.stat().st_size > 1_000_000:
        log.replace(log.with_suffix(".log.old"))


def full(cfg, run, items=None):
    """n8n 없이 한 번에 돌릴 때"""
    out = {}
    if items: out["ingest"] = ingest(run, items)
    out["propose"] = propose(cfg, run)
    out["check"] = check_run(run)
    out["council"] = run_council(cfg, run)
    out["finalize"] = finalize(cfg, run)
    out["report"] = report(cfg, run)
    return out
