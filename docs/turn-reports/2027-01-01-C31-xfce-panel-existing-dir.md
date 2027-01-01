# C31 — 기존 `~/.config/xfce4` 폴더 존재·패널 파일 없음 시 기본 패널 배치 보완 (2027-01-01)

기준 커밋은 `439b7ed`이며, 워킹트리의 A29 미커밋 변경과 B33 보고서를 그대로 보존한 채 이어서 작업했다(노트북 SSH·재부팅·커밋·푸시·비공개 파일 수정 없음). 파일 이름의 날짜는 지정된 주기를 따랐다.

## 1. 문제 배경과 수정 근거

B33에서 A29의 `xfce4-panel.xml`과 `66gbgo-xfce-panel`을 노트북에 배포해 첫 로그인 `plugin-19=pulseaudio` 실행·`gbgo-xfce-keys`의 `enable-keyboard-shortcuts=false` 자동 적용·사용자 변경(`true`·크기 30)의 재로그인 유지를 확인했으나, 한 가지 한계가 남아 있었다.

- 이전 `66gbgo-xfce-panel`은 `mkdir -- "$xd" 2>/dev/null || exit 0`로 `~/.config/xfce4` 디렉터리가 이미 존재하면 바로 건너뛰었다.
- 따라서 첫 Xfce 로그인 전에 다른 세션에서 `xfce4-terminal` 등을 실행해 `~/.config/xfce4` 폴더가 미리 생긴 사용자는 `xfce4-panel.xml`이 없는데도 새 기본 패널(PulseAudio 음량 플러그인 포함)을 받지 못하고 Debian 기본 패널(음량 표시 없음)이 생성됐다.
- 반대로 패널을 이미 사용·수정(플러그인 삭제 포함)한 사용자는 `xfce4-panel.xml` 파일이 존재하므로, 건너뜀 기준을 "폴더 존재"에서 **"`xfce4-panel.xml` 존재"**로 좁히면 기존 사용자의 패널 설정과 `~/.config/xfce4` 안의 다른 파일·디렉터리를 전혀 건드리지 않고 기존 폴더+패널 파일 없음 케이스만 안전하게 처리할 수 있다.

## 2. 수정 diff 요약

1. **[`livebuild/files/xfce4/66gbgo-xfce-panel`](livebuild/files/xfce4/66gbgo-xfce-panel)**
   - 링크 검사 범위를 `$cfg/xfce4`에서 최종 부모 경로 **`$cfg/xfce4/xfconf/xfce-perchannel-xml`**로 확장(`realpath -ms` = `realpath -m`)해 상위(`$XDG_CONFIG_HOME`, `xfce4`)뿐 아니라 중간 디렉터리(`xfconf`, `xfce-perchannel-xml`)의 심볼릭 링크도 따라 쓰지 않는다.
   - 대상 파일 `$dst` = `$dir/xfce4-panel.xml`의 존재·링크 여부(`[ ! -e "$dst" ] && [ ! -L "$dst" ] || exit 0`)로 건너뜀을 판단한다. 이미 `xfce4-panel.xml`이 있으면 파일·링크를 절대 덮어쓰지 않는다.
   - `$xd`, `$xd/xfconf`, `$dir` 세 단계 중 없는 디렉터리만 개별 생성하고 이번 실행이 만든 디렉터리만 `mk_xd`·`mk_xfconf`·`mk_dir`로 추적한다. 복사(`cat`) 실패 시 `trap`이 임시 파일과 **이번에 새로 만든 빈 디렉터리만** `rmdir`로 정리하므로, 기존 사용자의 빈 `~/.config/xfce4` 폴더를 지우지 않고도 다음 로그인 재시도를 보장한다.
   - 기존 A29/C30 안전장치(`xfce4-panel`·`pulseaudio.desktop` 존재, Xfce 세션 `$STARTUP` 판별, 일반 사용자 `uid > 0`, 절대·비링크 `$HOME`/`$XDG_CONFIG_HOME`, `umask 077` 0600 임시 파일 + `ln -T` 비덮어쓰기 게시, `( ... ) || true` 로그인 미차단)를 모두 유지했다.
2. **[`livebuild/build-lib.sh`](livebuild/build-lib.sh)**
   - `xfce_panel_files` 주석을 새 동작(기존 `xfce4-panel.xml` 및 다른 설정 보존)에 맞게 1줄 정리했다.
3. **[`tests/test_userspace.py`](tests/test_userspace.py), [`tests/mutants.py`](tests/mutants.py)**
   - `Userspace.test_xfce_panel_init` 확장:
     - 기존 `~/.config/xfce4/terminal/terminalrc` + `xfconf/xfce-perchannel-xml/xfce4-terminal.xml`이 있고 `xfce4-panel.xml`만 없는 경우 → `xfce4-panel.xml`(0600, `nlink=1`) 생성 및 기존 두 파일 원형 보존 확인.
     - 기존 `~/.config/xfce4/terminal/terminalrc`만 있고 `xfconf/`가 없는 경우 → 필요한 중간 디렉터리만 생성하고 기존 파일 보존 확인.
     - 기존 `xfce4-panel.xml` 보존, 중간 디렉터리(`xfconf`, `xfce-perchannel-xml`)가 외부 실재 디렉터리를 가리키는 심볼릭 링크 거부, `$dst` 댕글링 링크 거부, `~/.config/xfce4`가 일반 파일인 경우 보존·로그인 유지 확인.
     - `cat` 복사 실패 시 신규 홈은 빈 `xfce4`까지 정리, 기존 빈 `~/.config/xfce4`가 있던 홈은 새로 만든 `xfconf`만 정리하고 기존 빈 `xfce4`를 보존한 뒤 재시도 성공 확인.
   - `tests/mutants.py`: 기존 구버전 전제 변이 2개를 새 동작·보안 불변식에 맞는 변이 5개(`기존 xfce4 폴더 존재만으로 건너뜀`, `중간 디렉터리 링크를 따라 씀`, `복사 실패 후 빈 디렉터리 잔존`, `복사 실패 시 기존 빈 xfce4 폴더 삭제`, `쓰기 실패 뒤 부분 파일 게시`)로 교체·추가해 패널 변이 총 16개(전체 변이 202개)를 구성했다.
4. **[`PLAN.md`](PLAN.md), [`README.md`](README.md)**
   - B33 실기 확인(첫 로그인 `plugin-19=pulseaudio` 실행·`gbgo-xfce-keys` `false` 자동 적용·사용자 변경 `true`/크기 30 재로그인 유지), A29 `verify-rootfs.sh` 패널 실행 파일·arm64 모듈 검사, 그리고 C31의 기존 폴더+패널 파일 없음 보완 및 남은 실기 항목을 최소 반영했다.

## 3. 검증 결과

- `tests/mutants.py` 패턴 유일성: 전체 **202개 중 202개** 정확히 1회 일치(`BAD: []`).
- `python tests/mutants.py "패널"`: **16개 중 16개 검출, 놓침 0개** (수정 전/결함 상태에서 모두 실패 확인).
- 전체 엄격 시험 `GBGO_TEST_STRICT=1 sh scripts/test.sh`: **OK (건너뜀 0, 총 363개 통과 — build 63, esp 8, drivers 8, userspace 60, flash 53, setup 171)**.
- 정적·위생 검사: `sh -n`, 변경 파일 전체 LF, `git diff --check`, 개인정보/식별자 미포함 확인.

## 4. 남은 실기 확인과 D 반영점

- **남은 실기 확인**:
  - 보완된 C31 `66gbgo-xfce-panel`의 노트북 재배포(`xfce4-panel.xml`은 변경 없음)와 기존 `~/.config/xfce4` 폴더(패널 파일 없음) 케이스의 원격/실기 확인.
  - 소유자 직접 확인: 실제 화면의 음량 아이콘 표시·클릭/스크롤 조절, 물리 음량(F6/F7/F8)·밝기(F2/F3) 키 단일 동작, 소리 듣기와 헤드폰, 로그인 화면·키보드/터치패드·한영 전환·덮개 절전 복귀.
  - 비공개 28단계에 `install_xfce_panel "$R"` 반영.
- **D 취합 참고**:
  - A29·B33·C31 보고서와 공개 변경을 함께 커밋·푸시한다(B33 보고서의 "폴더가 이미 있으면 템플릿을 넣지 않는다" 한계는 C31에서 해소됐고 `PLAN.md`·`README.md`에 반영됨).

## 5. D32 정합

- `PLAN.md`·`README.md`·`docs/reviews/2027-01-01-full-audit.md`를 A29·B33·C31과 대조해 템플릿·훅·`install_xfce_panel`·`verify-rootfs.sh` 강화(패널 실행 파일·arm64 플러그인 본체·실제 경로), B33 실기 배포·첫 로그인/재로그인 확인, C31 기존 `~/.config/xfce4` 폴더+패널 파일 없음 보완과 중간 디렉터리 링크·복사 실패 정리·기존 파일 보존을 정합했다.
- C31 보완 훅 노트북 재배포·기존 폴더 케이스 실기 확인, 실제 화면 음량 아이콘 표시·클릭/스크롤·물리 음량/밝기 키·소리 듣기, 비공개 28단계 `install_xfce_panel` 반영은 남은 일로 유지했다. B33 보고서의 폴더 존재 시 건너뜀 한계는 C31에서 해소됐다고 표시했다.
