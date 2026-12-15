# 아키텍처 및 툴킷 개발 규칙 (Architecture & Development)

툴킷(`um`) 자체를 수정·유지보수할 때 따라야 하는 코드 구조, 플랫폼 제약, 테스트 및 스킬 동기화 규칙을 정리한다.

## Python 환경 및 모듈 구조
- **Python 3.10+**, 의존성: `Pillow`, `numpy`, `PyYAML` (`bin/um`을 통해 `uv`가 자동 관리).
- 코드는 `um/` 디렉터리에 위치하며, **CLI 그룹당 1개의 모듈**로 구성한다.
- 각 모듈은 `register(sub)` 함수를 구현해야 하며, 모듈 docstring이 해당 그룹의 `--help` 텍스트 역할을 겸한다.
- 전체 CLI 그룹 목록은 `um/cli.py`의 `GROUPS`에 등록되어 있다.

## Windows 도구 및 C# 5 제약
- `um/ps1/*.ps1` 스크립트는 **C# 5**(Windows PowerShell 5.1 내장 컴파일러) 코드를 임베드한다.
- 따라서 다음 C# 6+ 문법은 **사용 금지**다:
  - 문자열 보간 (`$"..."`)
  - `out var`
  - 식 본문 멤버 (`=>`)

## 스킬 사본 동기화 (`skills/`)
- 스킬(`skills/*/SKILL.md`, Agent Skills 포맷)은 각 에이전트가 탐색하는 경로에 사본으로 배포된다:
  - Antigravity: `.agents/skills`
  - Claude Code: `.claude/skills`
- `skills/`를 수정한 뒤에는 반드시 두 사본 디렉터리에 다시 복사해야 한다(사본 내용이 서로 다르면 테스트가 실패한다):
  ```bash
  rm -rf .agents/skills .claude/skills && cp -r skills .agents/skills && cp -r skills .claude/skills
  ```

## 테스트 및 검증
- 전체 단위 테스트 실행:
  ```bash
  uv run --with pytest pytest -q tests
  ```
- 지식 베이스 인덱스 무결성 검사:
  ```bash
  um kb check --index
  ```
- 배포 전 린트 검사:
  ```bash
  um publish check .
  ```

## 문서·스킬 문구 규칙 (Wording)
- 특정 에이전트에 관한 섹션을 제외하고, 스킬과 문서는 **에이전트 중립적 표현**(특정 제품명 대신 `"the agent"`)을 유지한다.
