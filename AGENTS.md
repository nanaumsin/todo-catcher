# AGENTS.md — Todo Catcher

코딩 에이전트(Codex / Claude Code)는 세션을 시작할 때 이 파일을 먼저 읽는다.

## 프로젝트 요약
팀플 대화를 붙여넣으면 LLM(OpenAI 호환 API, 기본 Gemini)이 할 일을 뽑고, 코드가 검증해서 마감 순으로 정리하는 Flask 웹 서비스.
설계와 규칙 목록은 `docs/plan.md`에 있다.

## 개발 순서 (TDD)
1. 구현 전에 실패하는 테스트를 먼저 쓴다.
2. `pytest`로 **기대한 이유로** 실패하는지 확인한다.
3. 테스트만 먼저 커밋한다: `test: ...`
4. 테스트를 통과시키는 최소한의 구현을 쓴다.
5. 전체 테스트가 통과하면 커밋한다: `feat: ...` 또는 `fix: ...`
6. 정리가 필요하면 테스트가 통과하는 상태에서만 고치고 `refactor: ...`로 커밋한다.

## 반드시 지킬 것
- 테스트는 실제 LLM이나 네트워크를 부르지 않는다. `LLMClient`에 가짜 `post`를 주입한다.
  (`tests/conftest.py`가 소켓 연결을 막아 두었다. 이것을 끄지 않는다.)
- 현재 날짜가 필요한 함수는 `today`를 인자로 받는다. 함수 안에서 `date.today()`/`datetime.now()`를 부르지 않는다.
- API 키는 환경 변수 `LLM_API_KEY`로만 읽는다. 코드, 테스트, 문서 예시, 로그에 실제 키를 쓰지 않는다.
- LLM 응답은 그대로 믿지 않는다. `app/extract.py`의 검증을 통과한 것만 저장한다.
- 다른 사용자의 데이터는 조회·수정할 수 없어야 한다. 모든 보드 조회는 `user_id`로 거른다.
- `data/`, `.env`, `*.db`는 커밋하지 않는다.
- `main`에 직접 push하지 않는다. 기능 브랜치 → PR → CI 통과 → merge.

## 명령어
- 테스트: `python -m pytest -q`
- 로컬 실행: `python -m flask --app app.web run --port 8000`
- 컨테이너: `docker compose up -d --build`
