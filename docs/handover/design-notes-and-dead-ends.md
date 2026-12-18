# 설계 노트, 성능 판단 및 감사 이력 (Design Notes & Dead Ends)

이미 검토를 마쳤거나 의도적으로 채택하지 않은 최적화·설계 결정이므로 반복 시도(dead end)하지 않는다.

## `um kb` YAML 파싱 비용 및 캐싱 미도입 사유
- `kb search`와 `kb check`는 호출될 때마다 모든 노트의 YAML 프론트매터를 파싱한다(약 250개 노트).
- `parse()`는 `libyaml` 기반의 PyYAML `CSafeLoader`가 설치되어 있으면 이를 사용하고, 없으면 `SafeLoader`로 폴백한다. 이 변경으로 파싱 시간이 약 `0.38 s`에서 약 `0.15 s`로 단축되었다.
- **프로세스 내 캐싱(per-process caching)은 추가하지 않았다:** CLI는 1회 호출당 한 번만 파싱하므로 프로세스 내 캐시가 도움이 되지 않는다.

## `bin/um` 초기 구동 지연
- `bin/um` 실행 시 남아 있는 약 `1 s`의 구동 비용은 Python 코드 문제가 아니라 `uv` 부트스트래핑 비용이다.
- 이를 줄이려고 `um/` 내부 코드를 불필요하게 "최적화"하지 않는다.

## `um scan` 파일 인덱스 (`Index`) 설계
- `Index`는 `MAX_DEPTH`와 `MAX_ENTRIES`로 탐색 상한이 제한된 `os.walk`를 수행하며, 경로를 한 번만 소문자화해 저장한다.
- `find` / `has`는 설계상 이 목록에 대한 **선형 스캔(linear scan)** 을 수행한다. 게임 폴더 항목 수가 제한되어 있으므로 역인덱스(inverted index)를 구축할 가치가 없다.

## 코드 감사 상태 (2026-12-18, `v0.2.2`)
- 모든 `um/` 모듈을 검토한 결과 구조적 리팩터링이 필요하지 않음을 확인했다:
  - CLI 그룹당 1모듈 구조 유지
  - 공용 헬퍼는 `um/common.py`에 집중
  - 광범위한 `except` 절이나 `shell=True` 사용 없음
- 리소스 누수 및 Windows UTF-8 인코딩 보완:
  - `um/render3d.py` / `um/blender/render_sprites.py`: 임시 JSON UTF-8 쓰기·읽기, `with` 닫기, `try...finally`로 임시 설정 파일 정리
  - `um/video.py`: `contact()` / `compile_edl()` 임시 폴더 `try...finally` 정리, `Image.open` 핸들 즉시 해제, 짧은 영상 `fade_out` 시작 시각 `max(0.0, ...)` 클램핑
  - `um/win.py`: `Recorder` 로그 파일 핸들 보관 및 종료·예외 시 닫기, `download_ffmpeg` 실패 시 부분 zip 삭제, `config.json`/타이밍 `.json`/로그 UTF-8 명시
  - `um/scan.py` / `um/scan_detect.py` / `um/publish.py` / `um/kb.py`: `encoding="utf-8"`·`errors="replace"` 명시 및 `detect()`에서 `ix.path(e)` 중복 탐색 제거
  - `bin/um`: 수동 설치 안내 주석에 `pyyaml` 추가
- `um publish check .` 실행 시 업스트림 `knowledge/` 노트에 경고 2건(절대 사용자 경로 포함)이 남아 있으나, 업스트림 콘텐츠이므로 수정하지 않고 그대로 유지한다.
