# ✅ Todo Catcher — 팀플 대화에서 할 일 뽑기

팀플 단톡방이나 회의록을 붙여넣으면 **누가 / 무엇을 / 언제까지** 해야 하는지 뽑아서 마감 임박 순으로 보여 주는 웹 서비스입니다.
"제가 금요일까지 PPT 만들게요" 같은 약속이 대화에 묻혀 마감 직전에 스크롤을 뒤지는 문제를 해결합니다.

![보드 화면](docs/screenshots/board.png)

실제 LLM 한 번 돌려 보기: `python scripts/try_llm.py docs/sample_chat.txt` (키 필요)

## 무엇을 하나요
- 카카오톡 내보내기(`[이름] [오후 3:12] 메시지`), `이름: 메시지`, `[이름] 메시지` 형식을 읽습니다.
- **LLM(OpenAI 호환 API, 기본 Google Gemini)** 이 할 일을 JSON으로 뽑고, **코드가 검증**합니다: 근거 문장이 원문에 실제로 있어야 하고, 형식이 맞아야 하며, 중복은 제거합니다.
- "내일까지", "금요일까지", "다음 주 월요일", "12/9" 같은 표현을 날짜로 바꾸고 `지남 → 오늘 → 임박 → 여유 → 마감 없음` 순으로 정렬합니다.
- LLM 키가 없거나, 응답이 이상하거나, 호출이 실패해도 **규칙 기반 추출**로 계속 동작합니다. 화면에 대체 동작 여부가 표시됩니다.
- `/ops` 에서 LLM 호출 수·실패 수·검증에서 버린 항목 수·대체 동작 횟수를 볼 수 있습니다.

## 바로 실행하기

### Docker (권장)
```bash
cp .env.example .env          # LLM_API_KEY 를 채우면 LLM 사용, 비워 두면 규칙 기반으로 동작
docker compose up -d --build
# http://127.0.0.1:8088  → 회원가입 → 대화 붙여넣기
curl http://127.0.0.1:8088/health
```
계정과 보드는 `todo-data` 볼륨(`/data/app.db`)에 저장되어 컨테이너를 다시 배포해도 남습니다.

### 로컬 Python
```bash
pip install -r requirements-dev.txt
python -m pytest -q                          # 네트워크·API 키 없이 통과
python -m flask --app app.web run --port 8000
```
Windows PowerShell 에서 키를 쓰려면: `$env:LLM_API_KEY="..."` 후 실행.

## 환경 변수
| 이름 | 설명 | 기본값 |
|---|---|---|
| `LLM_API_KEY` | LLM API 키 ([Gemini 무료 키](https://aistudio.google.com/apikey)). 없으면 규칙 기반 대체 동작 | (없음) |
| `LLM_BASE_URL` | OpenAI 호환 주소 (ChatKHU 등으로 바꿀 수 있음) | `https://generativelanguage.googleapis.com/v1beta/openai` |
| `LLM_MODEL` | 모델 이름 | `gemini-flash-latest` |
| `LLM_REASONING_EFFORT` | 생각 모델의 추론량(지연 시간 제한). 지원 안 하는 모델이면 비움 | `low` |
| `DATA_DIR` | SQLite·세션 키 저장 위치 | `data` (컨테이너는 `/data`) |

## 구조
```
app/
  dates.py     마감 표현 파싱, 긴급도, 정렬          ← 순수 로직
  chat.py      대화 파싱, 참여자 목록                 ← 순수 로직
  extract.py   LLM 결과 검증 (근거·형식·중복·담당자)   ← 순수 로직
  fallback.py  규칙 기반 추출 (LLM 대체 동작)          ← 순수 로직
  llm.py       OpenAI 호환 LLM 클라이언트 (post 주입), 재시도·대체
  db.py, web.py, templates/   저장소와 웹
tests/         pytest (conftest.py 가 네트워크를 막음)
scripts/deploy.py   배포 + /health 확인 + 롤백
.github/workflows/ci.yml   test → build → deploy
```

## 테스트로 고정한 규칙
| 규칙 (X이면 Y) | 테스트 |
|---|---|
| 기준일이 화요일이면 "금요일까지" → 그 주 금요일, "다음 주 월요일" → 다음 주 월요일 | `test_dates.py` |
| "1/3"처럼 이미 지난 월/일 → 내년, "2/30" → 없음 | `test_dates.py` |
| 마감이 지났으면 `overdue`, 오늘 `today`, 3일 이내 `soon`; 완료 항목은 맨 뒤 | `test_dates.py` |
| LLM 근거 문장이 원문에 없거나 비어 있음 → 버림 (`no_evidence`) | `test_extract.py` |
| task 비었음 / 200자 초과 / 형식 틀림 → 버림 (`invalid_format`) | `test_extract.py` |
| 같은 담당자의 같은 할 일 → 하나만 (`duplicate`) | `test_extract.py` |
| 참여자가 아닌 담당자 → `미정` | `test_extract.py` |
| LLM 마감일이 `YYYY-MM-DD` 아님 → 근거 문장에서 다시 계산 | `test_extract.py` |
| 응답이 JSON 아님 → 정확히 1번 재시도, 2번 실패 → 규칙 기반 | `test_llm.py` |
| API 키 없음 → 네트워크 호출 0번, 규칙 기반 | `test_llm.py` |
| LLM 항목이 전부 검증 탈락 → 규칙 기반 | `test_llm.py` |
| "오늘 회의 내용 내일까지 올릴게요" → `까지` 앞의 "내일"이 마감, "2.5분"·"10/15장"은 날짜 아님 | `test_dates.py` |
| 카톡 날짜 배너가 있으면 "내일"은 붙여넣은 날이 아니라 **그 메시지를 쓴 날** 기준 | `test_chat.py`, `test_extract.py` |
| 근거가 5자 미만("넵") → 버림, "김민수: ..." 처럼 이름째 복사한 근거 → 인정 | `test_extract.py` |
| 담당자는 근거 문장의 화자이거나 근거에 이름이 나와야 함 (프롬프트 인젝션 차단) | `test_extract.py` |
| 링크가 들어간 할 일 → 버림 | `test_extract.py` |
| 다른 사용자의 보드/할 일 → 404 | `test_web.py` |
| CSRF 토큰 없는 POST → 400 | `test_web.py` |
| 서버 시계가 UTC 여도 "오늘"은 한국 날짜 | `test_web.py` |
| 배포 실패 시 이전 이미지가 다르면 복구, 없거나 같으면 새 컨테이너 중지 | `test_deploy.py` |
| 같은 DATA_DIR 로 앱을 다시 띄우면 계정·보드 유지 | `test_web.py` |

## CI/CD
`push → test → build → deploy`. `test` 가 실패하면 `build`, `deploy` 는 실행되지 않습니다.
`deploy` 는 self-hosted runner 에서 `scripts/deploy.py` 를 실행해 새 이미지로 교체하고, `/health` 가 `status: ok` 이면서 새 커밋을 보고할 때까지 기다립니다. 실패하면 이전 이미지로 되돌립니다.

GitHub → Settings → Secrets and variables → Actions:
`DOCKERHUB_USERNAME`, `DOCKERHUB_TOKEN`, `LLM_API_KEY` (배포 단계에서만 사용). 모델을 바꾸려면 Variables 에 `LLM_MODEL`. 키는 코드·테스트·이미지 어디에도 없습니다.

## 개발 방식
`AGENTS.md` 의 TDD 순서를 따릅니다. 커밋 기록에서 `test:` → `feat:` / `fix:` 쌍을 확인할 수 있습니다. 계획은 [`docs/plan.md`](docs/plan.md), 서브에이전트 리뷰 결과는 [`docs/review.md`](docs/review.md) 에 있습니다.
