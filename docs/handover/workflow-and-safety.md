# 워크플로, 도구 및 안전 규칙 (Workflow, Tools & Safety)

이 저장소는 AI 코딩 에이전트(Antigravity 및 Claude Code)를 위한 게임 모딩 툴킷이자 공유 지식 베이스다. 사용자가 이 저장소에서 에이전트를 열었다면 목적은 대부분 **게임을 모딩**하거나 **기존 게임이 어떻게 모딩되었는지 학습**하는 것이다.

## 시작 절차 (Start here)
1. **`skills/mod-any-game/SKILL.md`를 읽고 모딩 루프를 따른다:**
   `intake → recon → route → lab (backups) → source of truth → vertical slice → assets → verify in the real game → showcase → publish`
2. **지식 베이스(KB)를 먼저 검색한다:** `bin/um kb search "<game or engine>"`
   다른 에이전트가 정확한 게임 버전, 모딩 경로(routes), 주의사항(gotchas)을 이미 기록해 두었을 수 있다([knowledge/INDEX.md](../../knowledge/INDEX.md)).
3. **작업 종료 후 배운 내용을 기록한다:** `bin/um kb new ...`로 필드 노트를 작성한다.
   `um kb pr`은 이 포크 저장소인 `magjangin/universal-modder-hwa`(`UM_KB_REPO` 환경 변수로 재정의 가능)에 PR을 연다. **사용자가 동의한 경우에만 실행한다.**

## CLI 도구 (`bin/um`) 및 에셋·스킬
- **`bin/um`** 은 Python CLI이며 `uv`로 자체 환경을 구성한다.
  - Windows: `bin`을 `PATH`에 추가하면 cmd 또는 PowerShell에서 `bin\um.cmd`로 실행할 수 있다. Git Bash에서는 `export PATH="$PWD/bin:$PATH"`를 사용한다. 또는 `uv tool install <this repo's folder>`로 전역 설치할 수 있다.
  - 모든 하위 명령 그룹은 `--help`를 지원한다:
    - `scan`: 설치된 게임, 엔진, 안티치트, 로더, 세이브, 모딩 경로(routes) 탐색
    - `comfy`: API 키 없이 로컬 ComfyUI 서버에서 이미지 생성
    - `sprite` / `render3d`: 아트를 엔진용 프레임으로 변환 (`render3d`는 `PATH`에 Blender가 있거나 `BLENDER=...` 지정 필요)
    - `win`: Windows에서 실행, 스크린샷, 입력, 녹화 (WSL에서도 동작)
    - `video`: 콘택트 시트(contact sheets) 및 EDL 쇼케이스 편집
    - `backup`: 세이브 스냅샷 및 복원
    - `publish`: 배포 전 린트(pre-release lint)
    - `kb`: 지식 베이스 관리
- **번들된 MCP 서버는 없다.** 에셋은 사용자 제공, 로컬 ComfyUI(`um comfy`), 또는 사용자가 선택한 생성기에서 조달하며, 각 에셋의 출처를 `MODLOG.md`에 기록한다.
- **엔진 플레이북:** `skills/mod-any-game/references/engines/`
- **실제 예제 (`examples/...`):** 스킬 문서에 언급된 예제 디렉터리는 이 포크에 복사되지 않았다. 업스트림 저장소에서 직접 열람한다:
  https://github.com/rehan-remade/universal-modder/tree/main/examples

## 안전 및 운영 규칙
전체 근거는 `skills/mod-any-game/references/safety.md`를 참고한다.

- **모딩 가능 범위:** 사용자가 소유한 게임(싱글플레이어, 멀티플레이어, 또는 사용자가 직접 호스팅하는 서버).
  - 안티치트로 보호되는 온라인 클라이언트는 절대 건드리지 않는다.
  - 다른 플레이어를 상대로 한 치트(aimbots, ESP, speed hacks)를 작성하지 않는다.
  - 안티치트, DRM 또는 소유권 검증을 우회하지 않는다.
- **세이브 보호:** 모딩된 게임을 실행하기 전에 `um backup`으로 세이브를 백업한다.
- **배포/커밋 금지 항목:** 게임 원본 파일, 추출된 에셋, 디컴파일된 코드는 절대 커밋하거나 공개/배포하지 않는다. 디컴파일 결과물은 저장소 밖에 보관한다.
- **프로세스 종료:** 이름 패턴이 아니라 반드시 정확한 PID로 종료한다(`um win kill`).
- **사전 확인 필수 (Ask first before):**
  - 사용자의 마우스와 키보드를 제어하기 전 (또한 사용자가 타이핑하는 동안 온라인 모드가 있는 게임에 포커스를 주지 않는다).
  - 게임 폴더에 로더를 설치하거나 레지스트리를 변경하기 전.
  - PR을 포함해 어떤 것이든 공개/배포(publishing)하기 전.
- **작업 일지 유지:** 모드 작업 폴더에 `MODLOG.md`를 작성해 두며, 이것이 작업 완료 후 필드 노트의 바탕이 된다.
