# A22 — fcitx5 초기 프로필과 preload 독립 검토

2027-01-01, 기준 `bddb780`. 공개 워크트리에서만 검토하고 노트북과 비공개 빌드는 변경하지 않았다.

## Debian 패키지와 프로필 대조

WSL Debian에서 패키지를 설치하지 않고 임시 디렉터리에 내려받아 추출했다. [Debian의 fcitx5 5.1.12 소스](https://deb.debian.org/debian/pool/main/f/fcitx5/fcitx5_5.1.12.orig.tar.xz)도 대조했다.

- `src/lib/fcitx/inputmethodconfig_p.h`는 그룹의 `Name`, `Default Layout`, `DefaultIM`, `Items`와 항목별 `Name`·`Layout`을 정의한다. `src/lib/fcitx-config/marshallfunction.h`는 목록을 0부터 연속된 번호로 읽는다. `inputmethodmanager.cpp`는 등록된 입력기를 목록 순서대로 추가하고 그룹 순서를 적용한다. `inputmethodgroup.cpp`의 기본 입력기 선택과도 일치한다.
- `fcitx5` 5.1.12-2와 `fcitx5-hangul` 5.1.6-1의 자료에서 영문 기본 키보드 `keyboard-us`, `inputmethod/hangul.conf`와 `default/ko_KR`의 `0=hangul`을 확인했다. [기존 프로필](../../livebuild/files/fcitx5/profile)의 0번 영문·1번 한글, `DefaultIM=hangul`, `GroupOrder`의 `0=Default`를 유지했다.
- LightDM의 `01_debian.conf`는 `/etc/X11/Xsession`을 사용한다. `x11-common`의 Xsession은 `set -e`에서 `run-parts --list`로 고른 파일을 읽는다. 점 없는 65번 훅은 `im-config` 0.57-2의 `70im-config_launch`보다 앞선다. 공개 10·28단계의 `install_fcitx5_profile`과 `verify-rootfs.sh`는 두 시스템 파일의 root 소유·0644·원본 일치를 처리한다. 훅은 IM 환경 지정이나 데몬 실행을 맡지 않는다.

## 수정과 회귀 시험

- 수정 전 `tests/test_userspace.py`에서 root와 상대 경로 HOME에도 파일을 만들고, 템플릿 폴더의 다른 파일까지 복사하며, 사용자 파일이 0644로 생성됨을 재현했다. 끝에 슬래시가 붙은 XDG 설정 디렉터리 링크도 따라갔다.
- [65gbgo-fcitx5-profile](../../livebuild/files/fcitx5/65gbgo-fcitx5-profile)은 일반 사용자와 절대 HOME에서만 동작한다. 절대 경로인 XDG_CONFIG_HOME을 우선하고 그 외에는 HOME 아래 `.config`를 쓴다. 링크를 따라간 경로와 따르지 않은 경로가 다르면 건너뛴다. 같은 디렉터리의 0600 임시 파일에 프로필 하나만 완성한 뒤 `ln -T`로 기존 파일 없이 생성 가능한 경우에만 게시한다. 쓰기 실패와 동시 생성 시 임시 파일을 정리하고 로그인은 계속한다. 하드 링크 미지원 파일시스템에서는 초기화를 건너뛸 수 있다.
- WSL 일반 사용자로 임시 HOME에 12개 셸을 동시에 실행했다. 실제 입력기 실행 없이 바이너리 존재 검사와 원본 경로만 대체했다. 12개 모두 성공했고 원본과 동일한 0600 프로필 하나만 남았다. 경쟁에서 늦은 셸 8개는 표준 오류에 메시지를 남겼다.
- `scripts/test.sh`는 필수 항목을 줄 단위로 검사한다. `tests/test_build.py`는 대소문자를 보존해 섹션별로 프로필과 유닛을 검사한다. `tests/test_userspace.py`는 공백·글롭 문자, 기존 설정, 동시 게시, 부분 쓰기 실패와 로그인 지속을 시험한다. `tests/mutants.py`에는 항목 번호 누락, 동시 덮어쓰기, 쓰기 실패 뒤 게시, 우선순위의 섹션 오류를 반영했다.

## 검사 결과

- `GBGO_TEST_STRICT=1 sh scripts/test.sh`에서 322개 통과, 건너뜀 0개였다. 빌드 60, ESP 8, 드라이버 8, 사용자 공간 22, USB 기록 53, ESP 교체·복구 171개다.
- `tests/mutants.py`의 동시 실행을 2개로 제한해 `fcitx5` 6/6, `preload 설치` 4/4를 검출했다. 이전 실행 세션의 결과를 회수할 수 없어 전체 검사와 변이를 다시 실행한 결과이며 메모리 부족은 관찰하지 않았다. `git diff --check`도 통과했다.

## preload와 남은 일

- [B22 실기 기록](2027-01-01-B22-preload-deploy.md)과 공개 유닛의 `After=local-fs.target`, `Type=oneshot`, `RemainAfterExit=yes`, Nice 10, best-effort 우선순위 6, 실행 경로와 `multi-user.target`이 일치한다. 7파일 설치·재설치, root 소유와 0755/0644, 원본 비교, 활성화 링크 대상 검사가 맞아 변경하지 않았다. `git check-ignore -v`로 저장소 루트의 `/dts/build-out/` 제외를 확인했고 추적 중인 파일은 0개다.
- D는 `PLAN.md`의 Xsession 프로필 경로·권한 변경과 기존 Wayland 경로를 구분한다. 이번 수정은 Xsession 훅에만 적용했다. README의 설치 경로는 그대로 유효하다. 비공개 빌드 반영, 실기 첫 로그인에서 fcitx5 단일 시작·한영 전환·기존 설정 보존과 Wayland 비회귀, 재부팅 직후 preload 대기와 완료 표식 확인은 남아 있다.

## D23 정합

- 위 내용은 `bddb780` 기준 A22 작업 기록이다. 같은 날 B23이 `config`를 추가해 현재 fcitx5 초기 설정은 `profile`·`config`·Xsession 훅 세 파일이고, `verify-rootfs.sh`·`build-lib.sh`·시험도 세 파일을 다룬다.
- `PLAN.md`·`README.md`에는 세 파일 설치·검사, 노트북 배포 상태, 실기 미확인 항목과 비공개 28단계 반영 필요가 반영됐다.
