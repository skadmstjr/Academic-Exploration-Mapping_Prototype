"""윈도우에서 한 번에 켜기: CLI 확인 → worker 켜기 → Docker로 n8n 켜기 → 워크플로우 불러오기 → 브라우저 열기
bat 파일은 한글이 깨지기 쉬워서, 실제 일은 이 파이썬 파일이 한다."""
import hashlib, os, re, shutil, socket, subprocess, sys, time, urllib.request, webbrowser
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
STATE = ROOT / "pipeline" / "state"
env = dict(os.environ, PYTHONUTF8="1")
# 방금 설치해서 PATH에 아직 안 잡힌 CLI 자리를 더한다
extra = [Path.home() / ".local" / "bin", Path(os.environ.get("LOCALAPPDATA", "")) / "Microsoft" / "WinGet" / "Links",
         Path(os.environ.get("APPDATA", "")) / "npm"]
env["PATH"] = os.pathsep.join([str(p) for p in extra if p.exists()] + [env.get("PATH", "")])


def which(x): return shutil.which(x, path=env["PATH"])


def say(n, msg): print(f"\n[{n}/5] {msg}", flush=True)


def port_open(port):
    with socket.socket() as s:
        s.settimeout(1)
        return s.connect_ex(("127.0.0.1", port)) == 0


def main():
    say(1, "카운실 위원 CLI를 확인합니다")
    found = []
    for name, login in (("claude", "claude"), ("codex", "codex login"), ("gemini", "gemini")):
        p = which(name)
        print(f"  {name}: {'있음' if p else '없음'}")
        if p: found.append(name)
    if len(found) < 2:
        print("  위원이 2명보다 적습니다. 카운실_추가설치.bat 으로 설치한 뒤 다시 실행하세요.")
    if not (Path.home() / ".claude").exists() and "claude" in found:
        print("  Claude가 아직 로그인 전일 수 있습니다. 새 창에서 로그인 화면을 엽니다.")
        subprocess.Popen(["cmd", "/k", "claude"], env=env, creationflags=subprocess.CREATE_NEW_CONSOLE)

    say(2, "worker를 켭니다 (켜져 있던 worker는 끄고 새 코드로 다시 켭니다)")
    # 예전 감시 프로세스(worker_forever)도 끈다. 안 끄면 방금 끈 worker를 다시 켠다
    ps = subprocess.run(["powershell", "-NoProfile", "-Command",
                         "Get-CimInstance Win32_Process | Where-Object { $_.Name -like 'python*' -and $_.CommandLine -like '*worker_forever*' } | ForEach-Object { $_.ProcessId }"],
                        capture_output=True, text=True, errors="replace").stdout.split()
    for pid in ps:
        if pid.isdigit() and int(pid) != os.getpid(): subprocess.run(["taskkill", "/PID", pid, "/T", "/F"], capture_output=True)
    if port_open(8787):
        out = subprocess.run(["netstat", "-ano"], capture_output=True, text=True, errors="replace").stdout
        pids = set(re.findall(r"TCP\s+\S+:8787\s+\S+\s+LISTENING\s+(\d+)", out))
        for pid in pids:
            subprocess.run(["taskkill", "/PID", pid, "/T", "/F"], capture_output=True)
        time.sleep(2)
    if port_open(8787):
        print("  예전 worker를 끄지 못했습니다. worker 창을 닫고 다시 실행하세요.")
    else:
        subprocess.Popen([sys.executable, str(ROOT / "pipeline" / "scripts" / "worker_forever.py")], cwd=ROOT, env=env,
                         creationflags=subprocess.CREATE_NEW_CONSOLE)
        for _ in range(30):
            if port_open(8787): break
            time.sleep(1)
        print("  켜졌습니다 (새 창, 닫지 마세요)" if port_open(8787) else "  worker가 켜지지 않았습니다. 새 창의 오류를 확인하세요.")

    say(3, "Docker를 확인합니다")
    if not which("docker"):
        print("  docker 명령이 없습니다. Docker Desktop을 설치하고 다시 실행하세요."); return
    if subprocess.run(["docker", "info"], env=env, capture_output=True).returncode != 0:
        print("  Docker Desktop이 꺼져 있습니다. Docker Desktop을 켜고, 고래 아이콘이 멈추면 다시 실행하세요."); return

    say(4, "n8n을 켭니다 (처음에는 이미지를 받느라 몇 분 걸립니다)")
    r = subprocess.run(["docker", "compose", "up", "-d"], cwd=ROOT, env=env)
    if r.returncode: print("  n8n을 켜지 못했습니다. 위 오류를 Claude에게 보여 주세요."); return
    ok = False
    for _ in range(120):
        try:
            urllib.request.urlopen("http://localhost:5678/healthz", timeout=2); ok = True; break
        except Exception: time.sleep(2)
    if not ok: print("  n8n이 4분 안에 뜨지 않았습니다. docker compose logs n8n 의 내용을 Claude에게 보여 주세요."); return
    STATE.mkdir(parents=True, exist_ok=True)
    mark = STATE / "n8n_imported"
    wf = ROOT / "pipeline" / "n8n" / "academic-map-pipeline.json"
    digest = hashlib.sha256(wf.read_bytes()).hexdigest()
    if not mark.exists() or mark.read_text(encoding="utf-8").strip() != digest:   # 워크플로우 파일이 바뀌면 다시 불러와 같은 워크플로우를 덮어쓴다
        r = subprocess.run(["docker", "compose", "exec", "-T", "n8n", "n8n", "import:workflow",
                            "--input=/import/academic-map-pipeline.json"], cwd=ROOT, env=env)
        if r.returncode == 0: mark.write_text(digest, encoding="utf-8"); print("  워크플로우를 불러왔습니다")
        else: print("  워크플로우 불러오기에 실패했습니다. n8n 화면에서 Import from File로 pipeline/n8n/academic-map-pipeline.json 을 넣으세요.")
    else:
        print("  워크플로우는 이미 불러와 있습니다")

    say(5, "브라우저에서 n8n을 엽니다")
    webbrowser.open("http://localhost:5678")
    print("\n끝났습니다. n8n에서 계정을 만들고 「학문탐색 지도 수집·판정·검증」을 열어 Execute workflow를 누르세요.")
    print("매주 자동으로 돌리려면 오른쪽 위 Active를 켜세요. worker 창은 닫지 마세요.")


if __name__ == "__main__":
    main()
