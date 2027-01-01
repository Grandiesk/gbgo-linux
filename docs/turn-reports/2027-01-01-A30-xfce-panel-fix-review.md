# A30 · Xfce 패널 초기화 훅 재검토

기준 커밋은 `d545107`이다. 공개 워크트리에서만 검토했다.

## 확인과 수정

- `livebuild/files/xfce4/66gbgo-xfce-panel`은 Xsession의 55번 이후, 세션 시작 전 실행된다. 일반 사용자의 Xfce 세션에서 절대 경로인 XDG_CONFIG_HOME을 우선하고 나머지는 HOME 아래 .config를 쓴다. 공백이 있는 경로, 기존 xfce4 폴더와 다른 설정, 기존 패널 파일과 끊어진 링크를 구분한다. 서브셸 실패는 로그인을 막지 않는다.
- 최초 링크 검사 후 mkdir 도중 마지막 디렉터리가 링크로 바뀌면 외부 디렉터리에 XML을 쓸 수 있었다. 생성 후 물리 경로를 다시 대조하고 확인한 작업 디렉터리 안에서 상대 경로로 임시 파일과 대상 파일을 연다. 빈 복사본도 게시하지 않는다. umask 077과 덮어쓰지 않는 `ln -T`를 유지하고, 실패하면 임시 파일과 이번에 만든 빈 xfce4 하위 경로만 정리한다. 상위 설정 폴더 자체는 남는다. 모든 상위 경로의 생성·정리 경합을 원자적으로 차단하는 방식은 아니다.
- `scripts/verify-rootfs.sh`의 Xfce 조건부 검사는 기존 XML·훅의 원본 일치와 root 소유 0644 검사를 유지한다. 실행 권한이나 크기만으로 디렉터리와 링크가 통과하던 세 경로에 일반 파일·비어 있지 않음·실제 경로 일치 검사를 적용했다. 패널 실행 권한도 계속 확인한다.
- Debian arm64 패키지를 임시로 내려받아 설치 없이 `dpkg-deb -c`로 대조했다. `xfce4-panel 4.20.4-1`의 `/usr/bin/xfce4-panel`은 0755, `xfce4-pulseaudio-plugin 0.4.9-1`의 `/usr/share/xfce4/panel/plugins/pulseaudio.desktop`과 `/usr/lib/aarch64-linux-gnu/xfce4/panel/plugins/libpulseaudio-plugin.so`는 0644 일반 파일이다. 공개 Xfce 패키지 목록은 플러그인을 명시한다.

## 시험

- `tests/test_userspace.py`에서 mkdir 중 링크 교체, 빈 템플릿 뒤 재시도, 기존 빈 중간 경로 보존과 최초 링크 거부를 검사한다. `tests/test_build.py`는 세 경로 각각에 디렉터리와 링크를 대입한다. 수정 전 링크 경합에서 외부 XML 생성을 재현했고 모의 루트 6개 하위 사례도 모두 잘못 통과했다.
- `tests/mutants.py`에 게시 직전 경로 검사, 빈 복사본 검사, 일반 파일 검사, 실제 경로 검사 제거 변이 4개를 추가하고 기존 변이의 치환 대상을 맞췄다.

- 수정 후 `GBGO_TEST_STRICT=1 sh scripts/test.sh` 364개 통과(건너뜀 0). 패널 관련 변이 20개 모두 검출했고 `git diff --check`도 통과했다.

## 다음 확인

B는 C31과 A30을 포함한 훅을 재배포하고 패널 파일 없이 터미널 설정만 있는 계정과 기존 패널이 있는 계정을 각각 확인한다. 실화면의 음량 아이콘, F6/F7/F8과 F2/F3 한 번당 한 단계 동작, 실제 출력·음소거와 기존 Waybar 표시를 대조한다. 비공개 28단계의 `install_xfce_panel` 반영도 남았다. D는 기존 실기 결과가 A29 배포본 범위였음을 구분하면 된다. PLAN과 README의 초기화 조건은 그대로 유효하다.

## D33 정합

- B34가 A30·C31 훅을 노트북에 배포해 격리 홈에서 기존 폴더·파일 보존과 기존 패널 XML 보존을 확인했고, B35가 실제 로그인에서 기존 폴더·표식 파일 보존과 패널·플러그인 실행을 확인했다. B35에서 플러그인이 시작 시 `enable-keyboard-shortcuts=true`를 먼저 저장하는 P1 경합을 찾았고, C32가 `triggerhappy` 활성·`gbgo-volume` 실행 가능 시 훅이 `enable-keyboard-shortcuts=false`를 미리 넣도록 수정했다.
- `PLAN.md`·`README.md`·`docs/reviews/2027-01-01-full-audit.md`에 A30 검증 강화(의심 경로 `cd -P`/`pwd -P` 재확인, 빈 XML 미게시, `verify-rootfs.sh` 일반 파일·비어 있지 않음·실제 경로 검사)와 B34·B35·C32 결과, 남은 재배포·반복 첫 로그인 확인·화면/물리 키/소리·비공개 28단계 반영을 반영했다.
