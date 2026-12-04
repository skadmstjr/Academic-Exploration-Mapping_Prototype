"""CLI 진단: 판정기와 카운실이 쓰는 CLI를 작은 질문으로 하나씩 불러 보고 결과를 pipeline/state/diag.txt에 남긴다"""
import json, os, shutil, subprocess, sys, time, traceback
from pathlib import Path
ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from pipeline.worker.common import load_config
from pipeline.worker.decide import run_cli

cfg = load_config()
out = ROOT / "pipeline" / "state" / "diag.txt"
out.parent.mkdir(parents=True, exist_ok=True)
lines = [time.strftime("%Y-%m-%d %H:%M:%S"), f"python {sys.version}", f"cwd {os.getcwd()}"]
specs = [("판정기 " + k, v) for k, v in cfg["cli_deciders"].items()] + [("카운실 " + a["name"], a) for a in cfg["council"]["agents"] if "cmd" in a]
try:
    from pipeline.worker.council import gemini_api
    if os.environ.get("GEMINI_API_KEY"):
        lines.append("\n== 카운실 gemini (API): " + gemini_api({"model": ["gemini-flash-latest", "gemini-flash-lite-latest"]}, 'JSON 하나만 출력한다: {"ok": true}')[:300])
    else:
        lines.append("\n== 카운실 gemini (API): .env에 GEMINI_API_KEY가 없다")
except Exception as e:
    lines.append(f"\n== 카운실 gemini (API) 실패: {e!r}")
for name, spec in specs:
    exe = shutil.which(spec["cmd"][0])
    lines.append(f"\n== {name}: {exe}")
    if not exe: continue
    cmd = [exe] + spec["cmd"][1:]
    t = time.time()
    try:
        r = subprocess.run(cmd, input='JSON 하나만 출력한다: {"ok": true}', capture_output=True, text=True, encoding="utf-8", timeout=240)
        lines.append(f"code {r.returncode}  {time.time()-t:.1f}s")
        lines.append("stdout: " + (r.stdout or "")[:1500])
        lines.append("stderr: " + (r.stderr or "")[-1500:])
    except Exception as e:
        lines.append(f"예외 {time.time()-t:.1f}s: {e!r}")
out.write_text("\n".join(lines), encoding="utf-8")
print("\n".join(lines))
print("\n진단 결과를", out, "에 저장했습니다.")
