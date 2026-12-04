"""worker가 어떤 이유로 꺼져도 3초 뒤 다시 켠다. 꺼진 시각과 종료 코드는 pipeline/state/worker.log에 남긴다."""
import os, subprocess, sys, time
from pathlib import Path
ROOT = Path(__file__).resolve().parents[2]
LOG = ROOT / "pipeline" / "state" / "worker.log"
LOG.parent.mkdir(parents=True, exist_ok=True)
env = dict(os.environ, PYTHONUTF8="1")
while True:
    t = time.time()
    r = subprocess.run([sys.executable, "-m", "pipeline.worker.server"], cwd=ROOT, env=env)
    with open(LOG, "a", encoding="utf-8") as f:
        f.write(f"\n--- {time.strftime('%Y-%m-%d %H:%M:%S')} worker 종료 (코드 {r.returncode}, {time.time()-t:.0f}초 동안 켜져 있었음). 3초 뒤 다시 켭니다\n")
    print("worker가 꺼져서 3초 뒤 다시 켭니다", flush=True)
    time.sleep(3)
