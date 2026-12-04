"""n8n 없이 한 번 돌리기: 위키백과 API로 모으고 → 판정 → 검사 → 카운실 → 검토 목록
    python -m pipeline.worker.run_now --limit 3
n8n(도커)이 없을 때나 시험 삼아 적게 돌려 볼 때 쓴다. 수집 규칙은 n8n 워크플로우와 같다."""
import argparse, json, time, urllib.parse, urllib.request
from .common import load_config, run_id
from . import pipeline as P
from .server import plan


def fetch_wikipedia(f, ua):
    req = urllib.request.Request(f["url"], headers={"User-Agent": ua})
    with urllib.request.urlopen(req, timeout=60) as r:
        data = json.loads(r.read().decode("utf-8"))
    pages = list((data.get("query") or {}).get("pages", {}).values())
    if not pages or "missing" in pages[0]: return None
    p = pages[0]
    return dict(source="wikipedia", url=f["page"], seed=f["seed"], discipline=f["discipline"], title=f["seed"],
                text=(p.get("extract") or "")[:2500], links=[l["title"] for l in p.get("links", [])])


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--limit", type=int, default=3, help="씨앗 개념 수")
    ap.add_argument("--only", default="", help="학문 이름을 쉼표로 (예: 수학,물리학)")
    a = ap.parse_args()
    cfg = load_config()
    pl = plan({"limit": a.limit, "per": 1, "only": a.only})
    run = pl["run"]
    print(f"실행 {run}: 씨앗 {len(pl['seeds'])}개", ", ".join(s["name"] for s in pl["seeds"]))
    items = []
    for f in pl["fetch"]:
        if f["source"] != "wikipedia": continue
        try:
            it = fetch_wikipedia(f, pl["user_agent"])
            if it and (it["text"] or it["links"]): items.append(it); print("  모음:", f["seed"], f"링크 {len(it['links'])}개")
            else: print("  위키백과에 없음:", f["seed"])
        except Exception as e:
            print("  실패:", f["seed"], e)
        time.sleep(pl["delay_s"])
    if not items: print("모은 글이 없다"); return
    steps = [("모으기", lambda: P.ingest(run, items)), ("판정", lambda: P.propose(cfg, run)),
             ("검사", lambda: P.check_run(run)), ("카운실", lambda: P.run_council(cfg, run)),
             ("정리", lambda: P.finalize(cfg, run)), ("보고서", lambda: P.report(cfg, run))]
    for name, fn in steps:
        print(f"[{name}]", json.dumps(fn(), ensure_ascii=False)[:600])


if __name__ == "__main__":
    main()
