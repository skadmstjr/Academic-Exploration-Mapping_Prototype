"""설치 확인: python -m pipeline.scripts.check_setup"""
import shutil, os, subprocess, sys
from pipeline.worker.common import load_config
cfg = load_config()
print("파이썬", sys.version.split()[0])
for a in cfg["council"]["agents"]:
    exe = shutil.which(a["cmd"][0])
    print(f"카운실 {a['role']}: {a['name']} CLI", "있음 " + exe if exe else "없음 (설치·로그인하면 쓰인다)")
print("판정기 순서:", " → ".join(cfg["decider_order"]))
print("Jev 키:", "있음" if os.environ.get("TYPESAFE_API_KEY") else "없음 (decider_order에 jev를 넣을 때만 필요)")
print("도커:", "있음" if shutil.which("docker") else "없음 (n8n을 띄우려면 Docker Desktop 설치)")
r = subprocess.run([sys.executable, "build.py"], cwd="map", capture_output=True, text=True, encoding="utf-8")
print("지도 빌드:", "성공" if r.returncode == 0 else "실패\n" + r.stdout[-800:] + r.stderr[-800:])
