"""판정기: Jev(System One 결정 모델)와, 키가 없을 때 같은 모양으로 답하는 대역.
모든 판정기는 Jev 응답 모양 {"answers": {이름: {...}}} 을 돌려준다.
- jev: TypeSafe API (POST https://api.typesafe.ai/v1/systemone)
- jev-openrouter: OpenRouter의 결정 API
- cli:claude, cli:gemini: 내 PC에 로그인된 CLI가 Jev 모양으로 답한다 (API 키 불필요)
- mock: 시험용. 규칙으로 아무 답이나 만든다
Jev에는 예산 상한(원)이 있다. 넘으면 config의 on_budget에 따라 cli로 넘기거나 멈춘다."""
import json, os, shutil, subprocess, urllib.request, urllib.error
from .common import db, now, extract_json


class BudgetExceeded(Exception): pass


class Budget:
    def __init__(self, cfg, run):
        j = cfg["jev"]
        self.price = j["price_usd_per_m_input"]; self.rate = j["usd_krw"]; self.cap = j["budget_krw"]
        self.run = run

    def spent(self):
        with db() as c:
            return c.execute("select coalesce(sum(cost_krw),0) from spend").fetchone()[0]

    def cost(self, tokens): return tokens / 1e6 * self.price * self.rate

    def guard(self, est_tokens):
        if self.spent() + self.cost(est_tokens) > self.cap:
            raise BudgetExceeded(f"Jev 예산 {self.cap:,}원을 넘게 된다 (지금까지 {self.spent():,.1f}원)")

    def record(self, provider, tokens):
        with db() as c:
            c.execute("insert into spend (run, provider, input_tokens, cost_krw, created) values (?,?,?,?,?)",
                      (self.run, provider, tokens, self.cost(tokens), now()))


def _est_tokens(body):
    # 한국어는 글자 하나가 토큰 하나 남짓이라 넉넉히 센다
    return int(len(json.dumps(body, ensure_ascii=False)) * 1.2) + 50


class JevHTTP:
    def __init__(self, cfg, run, openrouter=False):
        j = cfg["jev"]
        self.openrouter = openrouter
        self.url = j["openrouter_url"] if openrouter else j["url"]
        self.model = j["openrouter_model"] if openrouter else j["model"]
        self.key = os.environ.get("OPENROUTER_API_KEY" if openrouter else "TYPESAFE_API_KEY")
        if not self.key: raise RuntimeError("Jev 키가 .env에 없다")
        self.budget = Budget(cfg, run)
        self.name = "jev-openrouter" if openrouter else "jev"

    def decide(self, state, questions):
        body = {"model": self.model, "state": state, "questions": questions}
        self.budget.guard(_est_tokens(body))
        req = urllib.request.Request(self.url, data=json.dumps(body).encode("utf-8"), method="POST",
                                     headers={"Authorization": f"Bearer {self.key}", "Content-Type": "application/json"})
        try:
            with urllib.request.urlopen(req, timeout=120) as r:
                res = json.loads(r.read().decode("utf-8"))
        except urllib.error.HTTPError as e:
            raise RuntimeError(f"Jev 오류 {e.code}: {e.read().decode('utf-8', 'replace')[:300]}")
        used = (res.get("usage") or {}).get("input_tokens") or _est_tokens(body)
        self.budget.record(self.name, used)
        return res


class CliDecider:
    """Claude Code CLI(내 계정 로그인)로 Jev와 같은 모양의 판정을 받는다"""
    def __init__(self, spec, name):
        self.cmd = spec["cmd"]
        exe = shutil.which(self.cmd[0])
        if not exe: raise RuntimeError(f"{self.cmd[0]} CLI를 찾지 못했다")
        self.cmd = [exe] + self.cmd[1:]
        self.field = spec.get("json_field")
        self.name = name

    def decide(self, state, questions):
        spec = {k: {"type": q["type"], "instructions": q["instructions"], "options": q.get("criteria")} for k, q in questions.items()}
        prompt = ("너는 판정기다. 아래 state를 읽고 questions의 각 질문에 답한다. 설명 없이 JSON 하나만 출력한다.\n"
                  "choice 질문은 options의 키 하나를 고르고, noul 질문은 참일 확률을 0~1로 준다.\n"
                  '출력 모양: {"answers": {"질문이름": {"type": "choice", "choice": "키", "confidence": 0.0~1.0}}}\n\n'
                  f"state:\n{json.dumps(state, ensure_ascii=False)}\n\nquestions:\n{json.dumps(spec, ensure_ascii=False)}")
        out = run_cli(self.cmd, prompt, self.field)
        res = extract_json(out)
        ans = res.get("answers", res)
        for k, q in questions.items():   # 없는 선택지를 고르면 버린다
            a = ans.get(k)
            if not a: continue
            a.setdefault("type", q["type"])
            if q["type"] == "choice" and a.get("choice") not in (q.get("criteria") or {}): ans.pop(k)
        return {"answers": ans, "model": self.name}


class MockDecider:
    """시험용: 첫 선택지가 아닌 그럴듯한 선택지를 고른다 (네트워크·CLI 없이 흐름만 확인)"""
    name = "mock"

    def decide(self, state, questions):
        ans = {}
        for k, q in questions.items():
            if q["type"] == "choice":
                keys = list(q["criteria"])
                pick = next((x for x in keys if x.startswith(("사용:AB", "선행:AB", "개념", "원리–응용"))), keys[0])
                ans[k] = {"type": "choice", "choice": pick, "confidence": 0.8}
            else:
                ans[k] = {"type": "noul", "noul": 0.8}
        return {"answers": ans, "model": "mock"}


def run_cli(cmd, prompt, json_field=None, timeout=900):
    """CLI에 프롬프트를 표준입력으로 넘긴다 (윈도우 .cmd에서 긴 인자가 깨지는 것을 피한다)"""
    # 윈도우: CLI를 따로 된 프로세스 그룹·창 없이 띄운다. 같은 콘솔을 쓰면 CLI가 끝날 때 보내는 중단 신호가 worker까지 꺼 버린다
    flags = (subprocess.CREATE_NEW_PROCESS_GROUP | subprocess.CREATE_NO_WINDOW) if os.name == "nt" else 0
    r = subprocess.run(cmd, input=prompt, capture_output=True, text=True, encoding="utf-8", errors="replace",
                       timeout=timeout, creationflags=flags)
    if r.returncode != 0: raise RuntimeError(f"{os.path.basename(cmd[0])} 실패(code {r.returncode}): {(r.stderr or r.stdout)[-800:]}")
    out = r.stdout
    if json_field:
        try: j = json.loads(out)
        except Exception: return out
        if isinstance(j, dict) and j.get("is_error"):
            raise RuntimeError(f"{cmd[0]} 오류: {j.get('result') or j.get('terminal_reason')} (로그인 상태를 확인한다)")
        out = j.get(json_field, out) if isinstance(j, dict) else out
    return out


class Decider:
    """설정의 순서대로 판정기를 고르고, 예산을 넘으면 다음으로 넘어간다"""
    def __init__(self, cfg, run):
        self.cfg, self.run = cfg, run
        order = cfg["decider_order"]
        self.chain, self.log = [], []
        for name in order:
            try:
                if name == "jev": self.chain.append(JevHTTP(cfg, run))
                elif name == "jev-openrouter": self.chain.append(JevHTTP(cfg, run, openrouter=True))
                elif name.startswith("cli:"): self.chain.append(CliDecider(cfg["cli_deciders"][name[4:]], name))
                elif name == "mock": self.chain.append(MockDecider())
            except Exception as e:
                self.log.append(f"{name} 건너뜀: {e}")
        if not self.chain: raise RuntimeError("쓸 수 있는 판정기가 없다: " + "; ".join(self.log))

    @property
    def name(self): return self.chain[0].name

    def decide(self, state, questions):
        while self.chain:
            d = self.chain[0]
            try:
                return d.decide(state, questions)
            except BudgetExceeded as e:
                self.log.append(str(e))
                if self.cfg["jev"].get("on_budget", "fallback") == "stop": raise
                self.chain.pop(0)
            except RuntimeError as e:   # 로그인 만료·사용량 초과 같은 오류는 다음 판정기로 넘긴다
                self.log.append(f"{d.name} 실패: {e}")
                if len(self.chain) == 1: raise RuntimeError(" / ".join(self.log))
                self.chain.pop(0)
        raise RuntimeError("판정기를 모두 썼다: " + "; ".join(self.log))
