# universal-modder-hwa (AGENTS.md)

**Antigravity**와 **Claude Code**용으로 정리된 게임 모딩 툴킷(`um` Python 3.10+ / `uv` CLI) 및 AI 에이전트 공유 지식 베이스(`knowledge/`)다.
[rehan-remade/universal-modder](https://github.com/rehan-remade/universal-modder)(MIT, 기준 커밋 `23902ef`)의 비공식 포크로, `fal` 관련 구성 요소(`um/fal.py`, `skills/fal-assets`, fal MCP, `FAL_KEY`)와 미사용 에이전트 설정을 제거했다.
에이전트 진입 시 주요 작업은 게임 모딩 수행 또는 기존 모딩 사례(`knowledge/`) 참조이며, 번들된 MCP 서버는 없다.

## 핵심 불변 규칙 (Always-On Invariants)
1. **모딩 루프 및 KB 우선 조회:** `skills/mod-any-game/SKILL.md` 루프를 따르고, 시작 전 `bin/um kb search "<game or engine>"`로 [knowledge/INDEX.md](knowledge/INDEX.md)를 먼저 조회하며, 종료 시 `MODLOG.md`와 `bin/um kb new`로 기록한다.
2. **안전 및 소유권 경계:** 사용자 소유 게임(싱글·로컬 멀티·직접 호스팅 서버)만 다루며, 안티치트 보호 온라인 클라이언트, 타인 대상 치트, 안티치트/DRM/소유권 우회는 절대 금지한다.
3. **사전 백업 및 PID 종료:** 모딩 실행 전 `um backup`으로 세이브를 백업하고, 프로세스 종료는 이름 패턴이 아니라 반드시 `um win kill`의 정확한 PID로 수행한다.
4. **사전 확인 필수 항목:** 마우스/키보드 제어(온라인 모드 포커스 주의), 게임 폴더 내 로더 설치·레지스트리 변경, PR(`um kb pr`)을 포함한 외부 공개·배포 전에는 반드시 사용자 동의를 구한다.
5. **저장소 위생 및 디컴파일 분리:** 게임 원본 파일, 추출 에셋, 디컴파일 코드는 절대 커밋·배포하지 않으며 디컴파일 결과물은 저장소 외부에 보관한다.
6. **스킬 사본 동기화:** `skills/` 수정 시 `.agents/skills`(Antigravity)와 `.claude/skills`(Claude Code)에 즉시 복사 동기화한다(불일치 시 테스트 실패).
7. **Windows C# 5 제약:** `um/ps1/*.ps1` 임베디드 C# 코드는 Windows PowerShell 5.1용 C# 5 문법만 사용한다(문자열 보간, `out var`, 식 본문 멤버 `=>` 금지).
8. **`-hwa` 격리 유지:** 플러그인(`universal-modder-hwa`), 상태 경로(`~/.universal-modder-hwa`, `%LOCALAPPDATA%\universal-modder-hwa`), KB 기본 저장소(`UM_KB_REPO=magjangin/universal-modder-hwa`)는 업스트림과 격리를 유지한다.

## 빌드 · 테스트 · 실행
- **CLI 실행 (`bin/um` / `uv`):**
  - Windows cmd/PowerShell: `bin`을 `PATH`에 추가 후 `bin\um.cmd <group> --help`
  - Git Bash / 전역 설치: `export PATH="$PWD/bin:$PATH"` 또는 `uv tool install .`
- **테스트 & 검증:**
  - 단위 테스트: `uv run --with pytest pytest -q tests`
  - KB 및 배포 린트: `um kb check --index` / `um publish check .`
- **스킬 사본 동기화:**
  - `rm -rf .agents/skills .claude/skills && cp -r skills .agents/skills && cp -r skills .claude/skills`
- **Claude Code 마켓플레이스 설치:**
  - `claude plugin marketplace add https://github.com/magjangin/universal-modder-hwa`
  - `claude plugin install universal-modder-hwa@universal-modder-hwa`

## 상세 문서 라우팅 (docs/handover/)
| 문서 | 다루는 내용 |
|---|---|
| [workflow-and-safety.md](docs/handover/workflow-and-safety.md) | 시작 루프, `bin/um` CLI 그룹, 에셋·플레이북 경로, 모딩 안전·사전확인·`MODLOG.md` 규칙 |
| [architecture-and-development.md](docs/handover/architecture-and-development.md) | `um/` 모듈 구조(`register(sub)`, `GROUPS`), C# 5 제약, 스킬 동기화, 테스트·문구 규칙 |
| [design-notes-and-dead-ends.md](docs/handover/design-notes-and-dead-ends.md) | KB YAML `CSafeLoader` 최적화, `uv` 부팅 비용, `um scan` 선형 스캔 설계, 2026-11-23 감사 결과 |
| [fork-and-upstream-sync.md](docs/handover/fork-and-upstream-sync.md) | 업스트림 `23902ef`/`3c4ac6c` 반영·제거 목록, `fal` 제거 후속 수정, `-hwa` 상태 경로·마켓플레이스 |
| [README.md](README.md) | 포크 개요 및 디렉터리 구성 요약 |
| [CLAUDE.md](CLAUDE.md) | Claude Code 플러그인 네임스페이스·훅·3인 에이전트 팀 실행 방식 |
