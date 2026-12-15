# 포크 이력, 제거 항목 및 업스트림 동기화 (Fork & Upstream Sync)

`universal-modder-hwa`는 [rehan-remade/universal-modder](https://github.com/rehan-remade/universal-modder) (MIT)의 비공식 포크로, **Antigravity** 및 **Claude Code** 환경에 맞게 정리하고 `fal` 관련 구성 요소를 모두 제거한 저장소다.

## 업스트림 계보 및 수동 추적 원칙
- **기준 커밋:** 업스트림 커밋 `23902ef` (2026-10)에서 포크됨.
- 업스트림을 자동으로 추적하지 않는다. 새 업스트림 변경분을 가져올 때는 아래의 제거(Removals) 및 `-hwa` 격리 규칙을 반드시 재적용해야 한다.

### 업스트림 반영 현황 (업스트림 `3c4ac6c`, 2026-11-06 기준 점검)
- **반영 완료 (Picked):**
  - 백업 안전성 강화 (#472, #483, #488: 절대 경로 `source`, 예약된 manifest, `common.inside` / `open_out` 기반 복원 검증)
  - `kb` 동기화/검사 (#468, #474, #396; `User-Agent`는 `universal-modder-hwa` 유지)
  - `gfxcapture` 이스케이프 처리 (#400)
  - `scan`의 PE data-directory 수정 (#442)
  - Project Paradise 2 노트 제거 (#466)
  - `scan` 호스트 탐지 + `game-recon/references/compatibility.md`
  - `publish check` 자가 설치 건너뛰기 (`_own_names`, `_loader_folder`)
  - `safety.md`의 콘솔 펌웨어 및 브리지 `Origin` 관련 조항 (2026-11-16)
- **의도적 미반영 (Not picked on purpose):**
  - `um sprixen` / `um voidless` (`fal`과 동일한 유료 에셋 API)
- **아직 미반영 (Not picked yet):**
  - CoD 도구 (`fastfile`, `iwi`, `weapon`, `iw-engine.md`), `blitz3d-decomp`, REA-first 문서 수정, 신규 `kb` 노트

## 포크에서 제거된 항목 및 코드 조정
- **제거된 파일·기능 (Removed):**
  - `fal` 관련 일체: `um fal` CLI (`um/fal.py`), `skills/fal-assets`, fal MCP 서버 (`.mcp.json` / `mcp.json` — fal MCP 전용), `FAL_KEY` 처리, `tests/test_fal_key.py`, `tests/test_um.py` 내 fal 테스트
  - 미사용 에이전트 설정: Codex, Cursor, VS Code / Copilot, Gemini CLI extension, OpenCode plugin
  - 기타 미포함: `examples/`, `docs/media`, 업스트림 `README`/CONTRIBUTING, GitHub workflows
- **`um comfy image --sprite`:** 기존에는 `um.fal`에서 `SPRITE_STYLE`을 import했으나, 해당 문자열을 `um/comfy.py` 내부로 옮겼다.
- **`um publish check`:** 더 이상 `fal` 키나 `fal_manifest.jsonl` 크레딧 라인을 찾지 않는다. 나머지 시크릿 탐지 패턴(Anthropic, OpenAI, GitHub, AWS 등)은 변경되지 않았으며, 테스트에서는 대신 Anthropic 형식의 가짜 키를 사용한다.

## `-hwa` 네임스페이스, 상태 경로 및 마켓플레이스 격리
업스트림 플러그인과 병행 설치해도 충돌하거나 조용히 가려지지(shadowing) 않도록 다음 항목들이 `-hwa` 이름으로 분리되어 있다.

- **플러그인 이름 및 PATH 훅:**
  - 플러그인 이름은 `universal-modder-hwa` (Antigravity용 `plugin.json`, Claude Code용 `.claude-plugin/plugin.json`).
  - PATH 훅 마커는 `universal-modder-hwa-path`로 설정되어 있어 업스트림 플러그인과 나란히 설치해도 서로 가리지 않는다.
  - 단, Python 패키지 이름은 여전히 `um`이므로 `PATH`에서 먼저 나오는 `bin/`이 우선 적용된다.
- **사용자별 상태 디렉터리 및 식별자:**
  - 백업·도구 디렉터리: `~/.universal-modder-hwa` (`UM_HOME` 환경 변수로 재정의 가능)
  - Windows 도구 디렉터리(ffmpeg 등): `%LOCALAPPDATA%\universal-modder-hwa`
  - `um --version`, `kb`의 `User-Agent`, 워커 접두사(`universal-modder-hwa:mod-game-worker`)도 `-hwa` 이름을 따른다.
  - **의도적으로 `universal-modder`를 유지한 항목:** 업스트림 저장소에 대한 링크와 크레딧, `LICENSE`, `knowledge/` 노트(업스트림 콘텐츠).
- **지식 베이스(KB) 기본 저장소:**
  - `UM_KB_REPO` 기본값은 `magjangin/universal-modder-hwa`다. 따라서 클론 외부에서 실행하는 `um kb search`는 이 저장소에서 동기화하고, `um kb pr`도 이 저장소에 PR을 연다.
  - 노트를 업스트림에 직접 보내려면 `UM_KB_REPO=rehan-remade/universal-modder`를 지정해 실행한다.
- **Claude Code 마켓플레이스 (`.claude-plugin/marketplace.json`):**
  - 이 파일 덕분에 저장소 자체가 `universal-modder-hwa`라는 이름의 Claude Code 마켓플레이스로 동작한다.
  - 설치 명령:
    ```bash
    claude plugin marketplace add https://github.com/magjangin/universal-modder-hwa
    claude plugin install universal-modder-hwa@universal-modder-hwa
    ```
  - `.claude-plugin/marketplace.json`이 없으면 `marketplace add`가 `"Marketplace file not found"` 오류로 실패한다. Mashup Prompter(`magjangin/mashup-mods-tool`)도 이 방식으로 본 저장소를 설치한다.
