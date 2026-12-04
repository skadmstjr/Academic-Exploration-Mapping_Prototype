"""후보를 map/links/40_auto_<실행>.py 한 파일에 적고 build.py로 검사한다 (워크플로우 7단계).
막는 검사(순환·역방향·계층 겹침·단계 역행·끝점 종류·없는 노드)에 걸린 줄은 빼고 이유를 남긴다."""
import json, re, pprint
from .common import MAP, db, clean
from .catalog import build_map

NONE_KEY = "없음"


def links_path(run): return MAP / "links" / f"40_auto_{run}.py"


def edge_line(e, label=None):
    fr = "" if not e.get("frame") or e["frame"] == NONE_KEY else e["frame"]
    lab = clean(label or e.get("label") or f"자동: {e['sentence']}")
    return f"{clean(e['src'])}|{e['type']}|{clean(e['tgt'])}|{lab}|후보|{fr}"


def node_line(n):
    return f"{n['name']}|{n['kind']}|{clean(n['parent_ref'])}||{clean(n.get('url'))}"


def write_file(run, nodes, edges, urls):
    srcs = [dict(id=f"auto:{run}", title=f"자동 수집 {run} (n8n·Jev·카운실 파이프라인)", kind="자동 수집",
                 url=None, detail="수집한 쪽: " + ", ".join(sorted(set(u for u in urls if u)))[:900])]
    body = ['"""pipeline이 만든 후보. 모두 상태 후보이며, 세미나원·전공자가 확인해야 검토·확정이 된다."""',
            f'SOURCE = "auto:{run}"', "SOURCES = " + pprint.pformat(srcs, width=200),
            "N = " + pprint.pformat([node_line(n) for n in nodes], width=200),
            "E = " + pprint.pformat([edge_line(e) for e in edges], width=200)]
    links_path(run).write_text("\n".join(body) + "\n", encoding="utf-8")


def load(run, statuses):
    with db() as c:
        rows = c.execute(f"select * from proposals where run=? and status in ({','.join('?' * len(statuses))})",
                         (run, *statuses)).fetchall()
    return [(r["id"], r["kind"], json.loads(r["payload"])) for r in rows]


def set_status(pid, status, reason=None, payload=None):
    with db() as c:
        if payload is None: c.execute("update proposals set status=?, reason=? where id=?", (status, reason, pid))
        else: c.execute("update proposals set status=?, reason=?, payload=? where id=?",
                        (status, reason, json.dumps(payload, ensure_ascii=False), pid))


def _names(p):
    return [p.get("src_name"), p.get("tgt_name")] if "src" in p else [p.get("name")]


def check_run(run, statuses=("proposed",), ok_status="checked"):
    rows = load(run, statuses)
    live = {pid: (k, p) for pid, k, p in rows}
    dropped = []

    def attempt():
        nodes = [p for k, p in live.values() if k == "node"]
        edges = [p for k, p in live.values() if k == "edge"]
        urls = [p.get("url") for p in nodes + edges]
        write_file(run, nodes, edges, urls)
        return build_map()

    for _ in range(4):   # 오류에 이름이 나온 줄을 빼고 다시 빌드한다
        code, out = attempt()
        if code == 0: break
        msg = out[-4000:]
        bad = [pid for pid, (k, p) in live.items() if k == "edge" and all(n and n in msg for n in _names(p))]
        bad += [pid for pid, (k, p) in live.items() if k == "node" and p["name"] in msg and "없는 노드" in msg]
        if not bad: break
        for pid in bad:
            dropped.append((pid, _reason(msg))); live.pop(pid)
    else:
        code, out = attempt()
    if code != 0:   # 그래도 안 되면 한 줄씩 더해 가며 걸리는 줄을 찾는다
        keep, pending = {}, dict(live)
        live.clear()
        for pid, v in pending.items():
            live[pid] = v
            code, out = attempt()
            if code != 0: live.pop(pid); dropped.append((pid, _reason(out[-1500:])))
        code, out = attempt()
    for pid, why in dropped: set_status(pid, "check_failed", why)
    warn = _warnings(live)
    for pid in live: set_status(pid, ok_status, warn.get(pid))
    return dict(kept=len(live), dropped=len(dropped), build_ok=code == 0, warnings=len(warn))


def _reason(msg):
    pats = [r"\[\d [^\]]+\][^\n]*", r"\S+ 순환:[^\n]*", r"없는 노드[^\n]*", r"없는 간선 종류[^\n]*", r"판정할 간선이 없다[^\n]*"]
    m = [x for p in pats for x in re.findall(p, msg)]
    return ("검사 실패: " + " / ".join(m))[:300] if m else "빌드 실패: " + msg.strip().splitlines()[-1][:200]


def _warnings(live):
    """checks.txt의 경고 ⑧ 틀 어울림 등에 걸린 후보는 표시만 한다"""
    p = MAP / "checks.txt"
    if not p.exists(): return {}
    txt = p.read_text(encoding="utf-8")
    out = {}
    for pid, (k, d) in live.items():
        if k == "edge" and d["src_name"] in txt and d["tgt_name"] in txt:
            for line in txt.splitlines():
                if d["src_name"] in line and d["tgt_name"] in line:
                    out[pid] = "경고: " + line.strip("- ")[:200]; break
    return out
