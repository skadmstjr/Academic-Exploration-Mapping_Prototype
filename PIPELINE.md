# 학문탐색 지도 수집·판정·검증 파이프라인

학문탐색 지도(SNU LnL 학생자율세미나 014)의 노드·간선을 늘리는 자동화다. 「노드·간선 추가 워크플로우」(노션)의 8단계를 그대로 옮겼다.

```
n8n (도커)                         worker (내 PC, python)                         map/ (학문탐색 지도)
──────────                         ─────────────────────                         ──────────────────
대상 가져오기  ── GET /targets ──▶  다른 학문과 덜 이어진 학문의 개념을 씨앗으로,
                                    robots.txt를 지킨 수집 목록
하나씩 수집 (위키백과 API·SEP·서울대)
글 정리 → 천천히(요청 간격)
worker에 넣기 ── POST /ingest ──▶  모은 글 저장 (pipeline/state/state.db)
판정          ── POST /propose ─▶  코드가 후보 쌍·선택지를 만들고 판정기(Claude → GPT, Jev는 선택)가 고른다
                                    · 새 노드: 종류 → 학문 → 붙일 단원·묶음
                                    · 간선: 종류+방향 (19종류 × 방향) → 역할 틀
빌드 검사     ── POST /check ───▶  links/40_auto_<실행>.py에 쓰고 build.py   ──▶  순환·역방향·계층 겹침·
                                    걸린 줄은 빼고 이유를 남긴다                       단계 역행·끝점 종류 검사
에이전트 카운실 ─ POST /council ─▶  Claude·GPT(Codex)·Gemini가 2라운드 토론
                                    (제안자·반론자·전공자, 다수결)
정리·재검사   ── POST /finalize ▶  통과·고친 것만 남기고 다시 빌드
검토 목록     ── POST /report ──▶  pipeline/out/review_<실행>.md
DB에 넣기     ── POST /publish ─▶  (켜 둔 경우만) Supabase에 schema·seed
```

원칙은 지금까지와 같다.

- 판단과 배치를 나눈다. 코드가 후보 쌍과 선택지(지도에 있는 노드, edgemodel의 종류·틀)를 만들고, Jev와 카운실은 그 안에서 고르기만 한다. 없는 노드를 지어낼 수 없다.
- 자동으로 들어간 것은 모두 상태 「후보」다. 카운실을 통과해도 후보이고, 세미나원·전공자가 출처를 확인해야 검토·확정이 된다.
- 키는 코드에 넣지 않는다. `.env`에만 두고 `.env`는 깃에 올라가지 않는다.

## 준비

1. **Python 3.10 이상**. 추가 설치는 없다 (표준 라이브러리만 쓴다).
2. **Docker Desktop** (n8n용).
3. **카운실 CLI**: 깔려 있고 내 계정으로 로그인된 것만 위원이 된다. 하나만 있어도 그 CLI가 세 역할을 나눠 맡는다.
   - Claude Code: `npm i -g @anthropic-ai/claude-code` → `claude` 한 번 실행해 로그인
   - Codex: `npm i -g @openai/codex` → `codex` 로그인
   - Gemini: `npm i -g @google/gemini-cli` → `gemini` 로그인
4. **판정기**: 기본은 Gemini CLI가 Jev와 같은 모양(선택지 중 하나 고르기)으로 판정한다. Jev를 쓰려면 console.typesafe.ai에서 키를 만들어 `.env`의 `TYPESAFE_API_KEY`에 넣고, `config.json`의 `decider_order`를 `["jev", "cli"]`로 바꾼다.

```
cp .env.example .env              (윈도우: copy .env.example .env)
python -m pipeline.scripts.check_setup
```

## 실행

도커가 없으면 `n8n_켜기_도커없이.bat`으로 n8n을 Node.js에서 바로 켤 수 있다 (Node.js 24 이상, 워크플로우는 `academic-map-pipeline.local.json`).

1. worker 켜기: `pipeline/scripts/start_worker.bat` (윈도우) 또는 `pipeline/scripts/start_worker.sh`
2. n8n 켜기: `docker compose up -d` → http://localhost:5678 에서 계정 만들기
3. n8n에서 **Workflows → Import from File** → `pipeline/n8n/academic-map-pipeline.json`
4. 「수동 실행」으로 한 번 돌려 본다. 매주 월요일 03시 실행은 워크플로우를 Active로 켜면 된다.
5. 끝나면 `pipeline/out/review_<실행>.md`를 열어 검토한다. 지도에 들어간 후보는 `map/links/40_auto_<실행>.py`에 있다.

n8n 없이 한 번에: `curl -X POST localhost:8787/run -d '{"run":"수동1","items":[...]}'`
흐름만 시험(네트워크·키·CLI 없이): `python -m pipeline.tests.run_mock`

## Jev 비용 상한

`config.json`의 `jev.budget_krw`(기본 30,000원)를 넘을 것 같으면 그 요청을 보내기 전에 멈춘다. 누적 사용량은 `pipeline/state/state.db`의 `spend` 표에 남고 `GET /budget`으로 볼 수 있다.

- 값은 입력 토큰 × `price_usd_per_m_input`(0.042달러/백만 토큰) × `usd_krw`(1,500원)로 센다. 실제 청구와 조금 다를 수 있어 환율을 넉넉히 잡았다.
- 상한에 닿으면 `on_budget`이 `fallback`일 때 Claude CLI로 넘어가고, `stop`이면 멈춘다.
- 이중 안전장치로 TypeSafe 콘솔에서도 월 사용 한도를 걸어 두는 것을 권한다.

## 수집 출처

| 출처 | 방법 | 가져오는 것 |
| --- | --- | --- |
| 한국어 위키백과 | 공식 API (`api.php`), User-Agent에 프로젝트를 밝힌다 | 첫 문단, 문서 안 링크 제목 |
| SEP | `config.json`의 `crawl.sep.entries`에 `{slug, seed, discipline}`를 적는다. robots.txt 확인 | 제목, Related Entries 제목만 (본문은 가져오지 않는다) |
| 서울대 교과과정·과목개요 | `crawl.snu.urls`에 주소를 적는다. robots.txt가 막으면 건너뛴다 | 제목, 본문 앞부분, 링크 글자 |

요청 사이는 `crawl.delay_ms`(1.5초)만큼 띄운다. 모은 글은 내 PC의 state.db에만 남고 깃에 올라가지 않는다.

## 카운실 규칙

- 1라운드: 위원마다 따로 판정한다 (통과·수정·기각, 고친 종류·방향·틀, 이유).
- 2라운드: 다른 위원의 판정을 이름 없이(위원 A·B) 보고 최종 판정을 낸다.
- 코드가 표를 센다: 통과 2표 이상이고 기각이 없으면 통과, 기각 2표 이상이면 기각, 같은 고침이 2표 이상이면 고쳐서 다시 검사, 그 밖에는 「사람이 봐야 하는 것」으로 넘긴다.
- 판정 기준은 `pipeline/worker/rules.md` (노션 워크플로우 3~6단계에서 옮김).
- CLI 명령은 `config.json`의 `council.agents`에서 바꿀 수 있다. CLI 버전에 따라 옵션이 다르면 여기를 고친다.

## 파일

```
map/                      학문탐색 지도 (build.py, edgemodel.py, majors/, links/ …)
  links/40_auto_*.py      파이프라인이 만든 후보 (N: 새 노드, E: 간선)
pipeline/
  config.json             예산·카운실·수집 설정
  worker/                 n8n이 부르는 서버와 단계 코드
  n8n/                    n8n 워크플로우 (가져오기용)
  scripts/                worker 켜기, 설치 확인
  tests/run_mock.py       흐름 시험
```
