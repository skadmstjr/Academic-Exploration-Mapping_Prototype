# 학문탐색 지도

2026-2 서울대학교 LnL 학생자율세미나 「학문탐색 지도 만들기」(거주와 배움, 014)의 결과물이다. 학문 분야를 처음 접하는 대학생이 그 학문의 구조를 파악할 수 있도록, 학부 과정의 개념과 관계를 지도로 보여 주는 웹 프로토타입이다.

- 사이트: https://skadmstjr.github.io/Academic-Exploration-Mapping_Prototype/
- 같은 사이트(Claude 아티팩트): https://claude.ai/artifact/UqZSqkpaSUezYZYdbq744W

사이트는 Supabase DB(`export_bundle()`)에서 데이터를 읽어 그린다. DB에 넣은 노드와 간선은 사이트를 다시 올리지 않아도 바로 반영된다. DB에 연결할 수 없는 곳(Claude 아티팩트처럼 외부 요청이 막힌 곳, 오프라인)에서는 `index.html` 안에 든 사본을 쓴다.

## 주요 기능

- 전공 지형도: 검색한 개념이 어느 단과대학과 전공에 속하는지 보여 준다.
- 학습 경로: 선행 관계를 따라 목표 개념까지 배울 순서를 보여 준다. 보는 깊이(입문, 넓게, 엄밀, 전부)를 조절할 수 있다.
- 지식 반경: 관심 개념의 주변 개념을 넓혀 볼 수 있다.
- 배우는 순서: 학문을 고르면 그 학문의 개념을 배울 순서대로 펼치고, 다른 학문에서 먼저 배울 개념을 옅게 함께 보여 준다.
- 관점 보기: 문제–해결, 주장–반론처럼 개념 사이 관계를 한 가지 관점으로 골라 볼 수 있다.

## 데이터 현황

| 구분 | 수량 |
|---|---|
| 학문 | 84 |
| 노드 | 4,105 |
| 간선 | 8,410 |
| 동의어 | 1,982 |
| 간선 상태 | 확정 5,067, 검토 920, 후보 1,885 |

기준 자료는 서울대학교 교과과정(단과대학 16개, 학과 86개, 2024 교과목 목록)과 분야별 표준 교재의 목차이다(`map/tocs`).

## 폴더 구성

| 경로 | 내용 |
|---|---|
| `index.html` | 학문탐색 지도 웹 프로토타입 |
| `data/` | 노드·간선 데이터 (`nodes.csv`, `edges.csv`, 전체 데이터 `academic-map.json`, DB용 `seed.sql`) |
| `map/` | 지도 데이터 원본과 빌드 코드. `python build.py`를 실행하면 `index.html`, `seed.sql`, `bundle.json`이 만들어진다. DB 구조와 DB 함수(`load_bundle`, `export_bundle`)는 `schema.sql`에 있다. |
| `pipeline/` | 노드·간선을 늘리는 n8n 자동화 워크플로우와 worker. 실행 방법은 [PIPELINE.md](PIPELINE.md)에 있다. |
| `docs/` | 기말보고서(hwp)와 포스터(pdf, png) |
| `archive/prototype-v7/` | 10월에 만든 이전 프로토타입 |
| `pitch/` | 발표 자료 |

## 다시 빌드하기

```
cd map
python build.py
```

Python 3.10 이상이면 추가 설치 없이 실행된다. 빌드할 때마다 순환, 역방향, 계층 겹침 등 10가지 규칙을 검사하고 결과를 `checks.txt`에 남긴다.

## 자동화 파이프라인

84개 학문의 관계를 사람이 모두 채우기는 어려워, 새 개념과 관계를 제안하는 과정을 n8n 워크플로우로 자동화하였다. 언어 모델은 코드가 제시한 선택지 안에서 관계의 여부와 종류, 방향만 판정하고, 노드 연결과 규칙 검사는 코드가 맡는다. 자동으로 추가된 관계는 모두 후보 상태로 들어가며, 사람이 확인한 뒤에 확정한다. API 키는 `.env`에만 두며 저장소에는 포함하지 않는다.

## 함께한 사람들

- 지도교수: 이현웅 (교육학과)
- 개설책임: 남은석 (조경·지역시스템공학부)
- 세미나원: 구재윤, 김수현, 김시윤, 김진서, 박시현, 박재영, 성민찬, 옥유준, 이은우, 정진서

## DB에 데이터 넣기

DB가 원본이다. 사이트는 DB를 읽는다.

- 직접 넣기: n8n이나 세미나원이 `nodes`, `edges` 등 표에 바로 넣는다. 쓰기는 로그인한 사용자만 할 수 있다.
- 파일에서 넣기: `map/`의 데이터 파일을 고치고 빌드한 뒤 `data/academic-map.json`을 깃허브에 올리고, Supabase SQL Editor에서 아래를 실행한다. 같은 id는 고치고 없는 것은 더하며, DB에만 있는 행은 지우지 않는다.

```sql
select extensions.http_set_curlopt('CURLOPT_TIMEOUT_MS', '120000');
select load_bundle(content::jsonb) from extensions.http_get('https://raw.githubusercontent.com/skadmstjr/Academic-Exploration-Mapping_Prototype/main/data/academic-map.json');
```
