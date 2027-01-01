# A31 · Xfce 첫 로그인 음량 단축키 경합 재검토

기준 커밋은 `ca4a2fb`다. 공개 워크트리에서만 검토했다.

## 판단 근거

- B35에서 미설정 상태로 패널을 먼저 시작하면 두 번 모두 플러그인이 `true`를 저장했고 미리 넣은 `false`는 유지됐다. C32의 66번 Xsession 훅은 Xfce 시작 전 새 패널 파일에만 값을 넣으므로 이 순서 문제를 피한다.
- 일반 사용자의 훅은 `/usr/local/sbin/gbgo-volume`이 실행 가능한 일반 파일인지 확인하고 `systemctl is-active --quiet triggerhappy.service`로 시스템 서비스를 조회한다. 음량 도구 자체는 실행하지 않는다. 서비스가 아직 시작 중이거나 시스템 버스나 명령을 사용할 수 없으면 원본을 복사한다. 이후 활성화 시점에 따라 플러그인이 먼저 값을 저장할 가능성은 남는다.
- 기존 XML은 값과 무관하게 건너뛴다. 이전 경합에서 저장된 `true`와 사용자의 의도적인 선택은 구분할 수 없어 자동 이관하지 않는다. README에 중복 동작 시 플러그인 설정에서 음량 단축키를 끄도록 명시했다.
- A30의 링크 검사와 물리 경로 재확인, 0600 임시 파일, 덮어쓰지 않는 `ln -T`, 실패 시 정리와 로그인 계속 동작은 유지했다. `verify-rootfs.sh`는 설치된 XML과 훅의 원본 일치·실제 경로·root 소유 0644 및 패널 실행 파일·플러그인 정보·arm64 모듈을 확인한다. 로그인 시점의 서비스 상태와 사용자 XML은 이 검사 범위 밖이다.

## 변경과 시험

- `scripts/test.sh`는 원본에서 정확한 치환 대상 줄이 하나인지 검사하지만 기존 훅은 같은 줄이 두 번 있어도 두 군데 모두 변환해 게시했다. `tests/test_userspace.py`에서 중복 템플릿으로 수정 전 `test_xfce_panel_init` 실패를 확인했다. `livebuild/files/xfce4/66gbgo-xfce-panel`의 awk가 일치 횟수를 세어 활성 조건에서 정확히 한 번일 때만 게시하도록 고쳤다. 임의 XML의 유효성을 실행 중 검사하는 기능은 아니다.
- 모의 systemctl 인자를 검사하고, 네임스페이스 없는 원본의 `/plugins/plugin-19`에 bool 속성 하나만 추가한 기대 XML과 생성본 전체를 공백 정규화 후 비교한다. 저장된 `false`가 다음 로그인에서도 유지되는지도 확인한다. `tests/mutants.py`에는 치환 대상 중복 허용, 사용자 서비스 조회, 시계 누락 변이를 추가했다.

- 수정 후 `GBGO_TEST_STRICT=1 sh scripts/test.sh` 364개 통과(건너뜀 0), 패널 변이 26개 모두 검출, 전체 변이 212개의 대상 문자열 각각 한 번 일치, `git diff --check` 통과.

## 다음 확인

B는 최신 훅을 `/etc/X11/Xsession.d/66gbgo-xfce-panel`에 root:root 0644로 재배포한다. 새 홈과 다른 Xfce 설정만 있는 홈에서 첫 로그인을 반복해 일반 사용자 권한의 서비스 조회와 `xfconf-query -c xfce4-panel -p /plugins/plugin-19/enable-keyboard-shortcuts` 결과가 매번 기대와 맞는지 확인한다. 기존 패널의 사용자 선택, 실제 아이콘·클릭·스크롤, F6/F7/F8 한 번당 한 동작, 음소거와 소리도 확인한다. D는 B35 실측과 보완 훅의 모의 시험을 구분해 취합하면 된다.

## D34 정합

- B36이 A31의 최신 훅(`7dd4249c…`)을 노트북에 배포해 깨끗한 홈 첫 로그인 3회 모두 `enable-keyboard-shortcuts=false`(플러그인/`gbgo-xfce-keys` 선후 무관), 일반 사용자 `systemctl is-active triggerhappy.service` `active`·종료 코드 0, X11/`FD618`·`fcitx5` 1개·실패 유닛 0을 확인했다. 첫 로그인 때 `triggerhappy`가 아직 시작 전이면 경합이 남을 수 있다는 한계를 `PLAN.md`·`README.md`·`docs/reviews/2027-01-01-full-audit.md`에 적었다.
- `PLAN.md`·`README.md`에 A31의 `plugin-19` 치환 대상 정확히 한 번 검사, 시스템 서비스 조회, 기존 패널의 `true`를 사용자 선택과 구분할 수 없어 자동 이관하지 않으며 수동 해제 안내를 한다는 점을 반영했다.
