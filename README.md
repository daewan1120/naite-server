<h1 align="center">naite-server</h1>

<p align="center">
  <b>무울</b> 목업 서버 · 기록 API, LLM 중계, 함께 숲
</p>

<p align="center">
  <img src="https://img.shields.io/badge/Python-3.11%2B-3776AB?style=flat-square&logo=python&logoColor=white" alt="Python 3.11+">
  <img src="https://img.shields.io/badge/FastAPI-0.115%2B-009688?style=flat-square&logo=fastapi&logoColor=white" alt="FastAPI">
  <img src="https://img.shields.io/badge/SQLite-local-003B57?style=flat-square&logo=sqlite&logoColor=white" alt="SQLite">
  <img src="https://img.shields.io/badge/pytest-19-success?style=flat-square" alt="pytest 19개">
  <img src="https://img.shields.io/badge/status-mockup-C8A27A?style=flat-square" alt="목업">
</p>

<p align="center">
  <a href="#빠른-시작">빠른 시작</a> ·
  <a href="#api">API</a> ·
  <a href="#환경변수">환경변수</a> ·
  <a href="#테스트">테스트</a> ·
  <a href="#문제-해결">문제 해결</a> ·
  <a href="https://github.com/daewan1120/naite">프로젝트 전체</a>
</p>

앱 [naite-app](https://github.com/daewan1120/naite-app)에 나중에 붙일 서버예요. **아직 앱과 연결하지 않았어요** (앱에는 인터넷 권한이 없어요).
설계 문서는 메인 저장소 [naite](https://github.com/daewan1120/naite)의 `설계/10_서버_DB설계.md`에 있어요.

- **기록 저장 API**는 개발용이에요. 출시본은 기록을 기기 안에만 둬요. `MUUL_ENABLE_RECORDS=0`이면 꺼져요.
- **LLM 중계**와 **함께 숲**은 목업 응답이에요. 나중에 Supabase와 실제 LLM으로 바꿔요.

## 빠른 시작

```bash
git clone --recurse-submodules https://github.com/daewan1120/naite.git
cd naite/naite-server
python -m venv .venv && . .venv/bin/activate      # Windows는 아래 참고
pip install -r requirements.txt -r requirements-dev.txt
uvicorn muul_server.main:app --port 8080 --reload
```

행동 시드를 앱 저장소에서 읽어서, 메인 저장소로 받으면 경로가 그대로 맞아요. 서버만 받았다면 `MUUL_SEED_PATH`를 정해 주세요.

### Windows (PowerShell)

> [!WARNING]
> OneDrive 폴더 안에 만든 가상환경은 Windows 앱 제어 정책이 DLL(pydantic_core)을 막을 수 있어요.
> 가상환경은 **OneDrive 밖**에 만들어 주세요. 코드는 지금 위치 그대로 써도 돼요.

```powershell
python -m venv $env:LOCALAPPDATA\muul\venv
& $env:LOCALAPPDATA\muul\venv\Scripts\python -m pip install -r requirements.txt -r requirements-dev.txt

cd naite-server   # 이 폴더
& $env:LOCALAPPDATA\muul\venv\Scripts\python -m uvicorn muul_server.main:app --host 0.0.0.0 --port 8080 --reload
```

- Swagger 문서: http://localhost:8080/docs
- Android 에뮬레이터에서: `http://10.0.2.2:8080`
- DB 파일: `data/muul.db` (지우면 처음부터. 행동 263개 시드는 시작할 때 앱의 `actions_seed.json`에서 자동으로 들어가요)

## 테스트
```powershell
& $env:LOCALAPPDATA\muul\venv\Scripts\python -m pytest -q -p no:cacheprovider
```

## API

| 묶음 | 경로 | 내용 |
|---|---|---|
| 기기 | `POST /v1/devices`, `DELETE /v1/devices/me` | 익명 기기 토큰 받기, 이 기기의 모든 데이터 지우기 |
| 기록 (개발용) | `/v1/actions`, `/v1/moods`, `/v1/steps`, `/v1/notes` | 앱 `RecordRepository`와 같은 모양 |
| | `/v1/days`, `/v1/day-marks`, `/v1/shown`, `/v1/safety-plan` | 하루카드, 흙·물 표시, 최근 본 행동, 내 버팀목 |
| | `GET /v1/export` | 내 기록 JSON 하나로 |
| LLM (목업) | `POST /v1/llm/analyze` | 글 → 감정 이름, 위기 여부 (개발용 헤더 `X-Mock-Crisis: 1`이면 위기로) |
| 함께 숲 (목업) | `/v1/forest/me`, `/v1/forest/groups`, `/v1/forest/trees/{id}/water` | 공유 켜고 끄기, 숲 묶음 3개, 물 주기 (같은 나무 하루 1번, 409 / 하루 제한 429) |

인증은 `Authorization: Bearer <기기 토큰>`이에요. 서버에는 토큰의 SHA-256만 저장해요. 전체 목록은 실행 뒤 `/docs`에서 볼 수 있어요.

## 써보기 (curl)
```bash
TOKEN=$(curl -s -X POST localhost:8080/v1/devices | python -c "import sys,json;print(json.load(sys.stdin)['token'])")
curl -s -X POST localhost:8080/v1/moods -H "Authorization: Bearer $TOKEN" -H "Content-Type: application/json" \
     -d '{"createdAt":1796000000000,"dayKey":"2026-12-01","mood":2}'
curl -s localhost:8080/v1/days/2026-12-01 -H "Authorization: Bearer $TOKEN"
```

## 환경변수
| 이름 | 기본값 | 설명 |
|---|---|---|
| `MUUL_DB_PATH` | `data/muul.db` | SQLite 파일 |
| `MUUL_SEED_PATH` | `../naite-app/app/src/main/assets/actions_seed.json` | 행동 시드 (메인 저장소에서 서브모듈로 받으면 그대로 맞아요) |
| `MUUL_ENABLE_RECORDS` | `1` | 기록 저장 API 켜기 |
| `MUUL_MIN_PEOPLE` | `20` | "도움이 됐던 한 걸음" 최소 인원 |
| `MUUL_WATER_DAILY_LIMIT` | `20` | 하루 물 주기 최대 |

## 구조
```
muul_server/
  main.py        앱 만들기, 라우터 등록
  config.py      환경변수
  db.py          연결(요청마다), 스키마, 시드
  schema.sql     테이블
  auth.py        익명 기기 토큰 (SHA-256만 저장)
  schemas.py     요청·응답 모양 (camelCase)
  analyzer.py    LLM 목업
  routers/       devices, records, llm, forest
tests/           pytest 19개
```

## 문제 해결

| 증상 | 해결 |
|---|---|
| `ImportError: DLL load failed` (pydantic_core) | OneDrive 안 가상환경을 Windows 앱 제어가 막아요. 가상환경을 `%LOCALAPPDATA%` 같은 OneDrive 밖에 만들기 |
| 시작할 때 시드 파일을 못 찾음 | `MUUL_SEED_PATH`를 `actions_seed.json` 경로로 |
| 처음부터 다시 | `data/muul.db` 지우기 |

## 보안 메모

목업이라 아래는 아직 없어요. 공개 서버로 쓰기 전에 Supabase(RLS)로 옮길 예정이에요.

- 요청 횟수 제한(물 주기 제외), HTTPS, 토큰 만료
- 공개 한마디의 위기·혐오 표현 서버 쪽 거르기, 신고 처리
