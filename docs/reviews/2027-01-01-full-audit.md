# 전체 검수 리포트 (2027-01-01)

- **검수 대상**: `Grandiesk/gbgo-linux` 작업트리 (`main` 기준 `280212d`, A20 미커밋 변경 포함)
- **검수 수행**: Neon (C 전체 검수 턴, 이 PC 로컬 파일·시험만 수행; 노트북 원격 조작·비공개 빌드 경로 수정 없음)
- **최종 판정**: **문제 없음 (반영·푸시 가능)** — 차단 결함 0건, 경미 문서 누락 1건 수정 완료, 전체 엄격 시험 및 관련 변이 시험 통과.

## 1. 검수 범위와 방법

1. **작업트리 및 A20 미커밋 변경 검토**: `git status -u`, `git diff --stat`, `git diff --check`, 전체 diff 및 신규 `livebuild/files/gbgo-modload` 코드·시험·변이 항목을 줄 단위로 검토했다.
2. **문서–구현 정합성 대조**: `PLAN.md`(Phase 0~4, 확인된 문제와 보류한 일, 실기 확인됨/남음 구분), `README.md`, `docs/build-record.md`, `docs/kernel-update.md`, `docs/gbgo-live-packages.tsv`, `docs/windows-drivers.md`를 실제 코드·검사 스크립트·테스트 이름·상대 링크와 대조했다.
3. **보안·비공개 경계 전수 검사**: 추적 파일 73개와 신규 `livebuild/files/gbgo-modload` 등 총 74개 파일을 대상으로 개인키, SSH 공개키, 토큰, MAC 주소, 빌드 PC 호스트명·사용자명, 사설 IP(`192.168.*`), 전화번호 패턴, `dts/build-out/` 추적 여부, 줄바꿈(LF) 및 파일 모드를 검사했다.
4. **자동 시험 및 변이 검증**:
   - `GBGO_TEST_STRICT=1 sh scripts/test.sh` 전체 실행 (0 건너뜀 확인)
   - `scripts/verify-rootfs.sh`의 `modload_order` 함수를 실제 `livebuild/files/gbgo-modload`에 직접 적용
   - `python tests/mutants.py 부팅` 실행 (A20 부팅 음량 변이 2건 포함 6건)
5. **규칙 준수·커밋 이력 검토**: `git log --merges`, 전체 24개 커밋 제목·날짜·대용량 파일 여부, 원격 `origin/main` 일치 여부를 확인했다.

## 2. 실행 명령과 결과 요약

| 검사 항목 | 실행 내용 | 결과 |
| --- | --- | --- |
| 공백·서식 검사 | `git diff --check` | 오류 없음 |
| 마크다운 상대 링크 | 전 문서(`*.md`) 상대 경로 존재 확인 | 깨진 링크 0건 |
| 시크릿·MAC·개인정보 스캔 | 추적·신규 74개 파일 정규식 전수 검사 | 검출 0건 (`tests/test_userspace.py`의 합성 시험 상수 제외) |
| `dts/build-out/` 제외 | `git ls-files` 및 디렉터리 확인 | 추적 0건, 6개 파일 원형 보존 |
| 줄바꿈(LF) 확인 | `livebuild/files/gbgo-modload` 바이트 확인 | `CRLF=False` |
| LTE 모듈 순서 검증 | `modload_order livebuild/files/gbgo-modload` | `MODLOAD_ORDER_OK` |
| 전체 회귀 시험 | `GBGO_TEST_STRICT=1 sh scripts/test.sh` | **`test.sh: OK (건너뜀 0)`** (`build` 59, `esp` 8, `drivers` 8, `userspace` 21, `flash` 53, `setup-*` 13개 스위트 모두 실패 0, 2m52s) |
| 변이 시험(부팅 계열) | `python tests/mutants.py 부팅` | **결함 6개 중 검출 6개, 놓침 0개** (`부팅 음량 60% 인상`, `부팅 음량 복원값 무시` 포함) |
| 커밋 이력 청결성 | `git log --merges`, 전체 커밋 제목·파일 크기 | 병합 커밋 0건, 24개 커밋 모두 영어 명령형 제목, 바이너리·이미지 미포함 |

## 3. 항목별 판정

### 3.1 A20 미커밋 변경 (`livebuild/files/gbgo-modload` 등) — **문제 없음**
- **보안·정제**: 공개 `livebuild/files/gbgo-modload`에는 진단용 ESP 훅(`gbgo-hook.sh`) 자동 실행, 마지막 저널·네트워크 주소 복사, 비밀번호·키·MAC·기기별 식별자가 포함되지 않았다.
- **부팅 음량 안전성**: 옛 `Master` 60% 인상을 제거했고, `alsactl restore 0` 뒤 복원된 `GBGO Softvol`(0% 포함)을 덮어쓰지 않는다. 컨트롤이 없을 때만 `timeout 5 aplay`로 1초 무음을 보내 컨트롤을 생성하고, `aplay`가 실패해도 `0%` 설정을 시도하며 실패 시 로그(`FAILED`)와 표준 오류 경고를 남기고 Wi-Fi 적재를 계속한다.
- **검사·시험 정합성**: `livebuild/build-lib.sh`의 `install_audio`가 심볼릭 링크 경로를 거부한 뒤 `755` 권한으로 `gbgo-modload`를 설치하며, `scripts/verify-rootfs.sh`의 `modload: alsa`와 `LTE 모듈 순서`를 모두 통과한다. `tests/test_build.py`, `tests/test_userspace.py`, `tests/mutants.py`가 정상·오류·회귀 경로를 검증한다.

### 3.2 문서 정합성 (`PLAN.md`, `README.md`, `docs/*`) — **경미 1건 발견 후 수정 완료**
- **발견(경미)**: `PLAN.md`의 "확인된 문제와 보류한 일 > 비공개 빌드의 덮개·오디오 설정" 문장이 `verify-rootfs.sh`의 거부 항목으로 `오디오 한 벌`만 적고 A20이 강화한 `modload: alsa`를 빠뜨리고 있었다.
- **조치**: `PLAN.md` 해당 문장에 `modload: alsa`를 추가해 `scripts/verify-rootfs.sh`와 일치시켰다.
- **기타 대조 결과**: Phase 0~4의 "실기 확인됨"과 "실기 확인 남음" 구분이 실제 테스트·배포 기록과 모순되지 않는다(`README.md` `시험 단계`의 "오디오 4종 설치" 표기도 실기 `gbgo-modload`가 아직 구버전인 상태와 일치). `docs/build-record.md`와 `docs/kernel-update.md`의 링크·절차·주의사항도 현재 코드와 일치한다.

### 3.3 참고 관찰 (비차단, 정보 수준)
- `livebuild/files/gbgo-modload` 29행 주석에 `rmtfs(-r)`로 요약돼 있으나 실제 서비스 인자는 `PLAN.md` Phase 4에 기록된 `rmtfs -r -P -s`다(동작 영향 없음).
- 초기 커밋(`28287e1`)에 포함된 `livebuild/files/` 내 9개 셸 스크립트는 저장소 모드가 `100644`지만 설치 단계에서 `install -m 755`를 사용하므로 동작에 영향이 없다. 이번 신규 `livebuild/files/gbgo-modload`는 최근 스크립트 기준에 맞춰 `100755`로 커밋한다.

## 4. 규칙 준수 평가

| 규칙 항목 | 판정 | 판단 근거 및 한계 |
| --- | --- | --- |
| 목표(`PLAN.md`) 범위 준수 | 적합 | 최근 24개 커밋과 A20 변경이 모두 Phase 0~4 안전성·문서·회귀 시험 범위 안에 있으며 무관한 파일 변경이나 과도한 리팩터링이 없다. |
| 비밀·키·MAC·개인정보 차단 | 적합 | 74개 파일 전수 스캔 검출 0건, `dts/build-out/` 미추적 확인, `git` 설정에 토큰 미저장. |
| 시험·문서·커밋 스타일 | 적합 | 전 커밋 영어 명령형 제목, 직선 이력(`origin/main` = `280212d`), 엄격 시험 건너뜀 0 및 변이 시험 유지. |
| 원격·노트북 작업 분리(B 전담) | 저장소 기록상 적합 (판정 한계 있음) | 공개 커밋·`PLAN.md`·`README.md` 기록상 실기 배포·검증은 모두 B(Opus) 턴으로 분리돼 있고 이번 C 검수 턴도 로컬 파일·시험만 수행했다. 다만 다른 워커의 내부 대화·터미널 로그는 이 세션에서 확인할 수 없으므로 저장소 이력과 작업트리 산출물 기준으로만 평가했다. |

## 5. 남은 위험 및 후속 확인 항목

1. **비공개 빌드 스크립트 동기화 완료, 실제 재빌드 남음**: 비공개 25·28단계에 공개 `gbgo-modload`, `install_audio`, `gbgo-lid.conf`, `gbgo-lte-status`, `gbgo-preload`/`gbgo-preload-wait`/`gbgo-preload.service` 설치와 28단계의 `install_fcitx5_profile`·`install_bt_addr`·`install_xfce_keys`·`install_xfce_panel`·`install_lte_history`을 2027-01-02 비공개 27·28단계 스크립트에 반영하고 오버레이 모의 실행(25 1회·28 2회, 종료 코드 0)을 마쳤다(B37). 다만 기존 루트에 실제 25→28 재빌드로 반영하기 전에는 `verify-rootfs.sh`가 실패한다. (D22 갱신: 공개 10·28단계와 검사·시험은 구현했고, 비공개 반영과 실기 확인이 남았다. D23 갱신: fcitx5 초기 설정은 `profile`·`config`·Xsession 훅 세 파일이고 실기 배포까지 확인했지만 비공개 반영은 남았다. D24 갱신: `gbgo-bt-addr`·유닛은 공개 10·28단계에 기본 비활성으로 설치·검사하고, 비공개 28단계 반영과 주소 없는 기기 실기 검증이 남았다. D25 갱신: Xfce 키 기본값 두 파일은 공개 Xfce 경로에 설치·실기 배포했고, 비공개 28단계 반영과 Xfce 세션 실기 검증이 남았다. D26 갱신: `gbgo-lte-history` 타이머 세 파일은 공개 10·28단계에서 기본 활성으로 설치·검사하고, 비공개 28단계 반영과 실기 누적 검증이 남았다. D27 갱신: 이력 저장 잠금·검증·회전·병합과 저장 이력 요약(`--saved`·기본 하단)까지 공개 구현·시험을 마쳤고, 노트북 배포·15분 자동 실행·재부팅 뒤 누적·실제 회전 확인과 비공개 28단계 반영이 남았다. D28 갱신: 조회 권한·중복 태그 마지막 유효 행(A27)과 회전본 `.1` 합산 조회(C28)까지 공개 구현·시험을 마쳤고, 회전본 합산 버전 노트북 배포·새 도구로 도는 자동 실행·재부팅 뒤 누적·실제 회전·비공개 28단계 반영이 남았다. D29 갱신: 공유/배타 최대 3초 대기 잠금·성공 후 출력(A28·B29)을 반영한 최신 도구를 노트북에 배포해 권한별 종료 코드·잠금 경합·수동 실행을 확인했고, 새 도구 자동 실행·재부팅 뒤 누적·실제 회전·비공개 28단계 반영이 남았다. D30 갱신: Xfce X11 세션 원격 시험(FD618 가속, fcitx5 단일, 기존 설정 보존, 로그아웃 3초 내 greeter)과 새 도구 15분 자동 실행 1회(23:35:29 성공)를 확인했고, 물리 화면 표시·입력·한영 전환·소리·덮개 절전·CRD·재부팅 뒤 시험과 비공개 28단계 반영이 남았다. D31 갱신: 2027-01-02 재부팅 뒤 LTE 이력 2부팅 누적·타이머 125.9초 자동 실행, logind `suspend/suspend/ignore` 적용, preload 성공, `Master` 미부활·`GBGO Softvol` 유지, 실패 유닛 0을 확인했고, Xfce 기본 패널 PulseAudio 플러그인 공개 구현(C30)을 반영했으며 물리 화면 표시·입력·한영·소리·덮개 복귀·CRD·실제 회전·비공개 28단계 반영이 남았다. D32 갱신: Xfce 기본 패널 템플릿·훅을 노트북에 배포해 첫 로그인 `plugin-19=pulseaudio` 실행·`gbgo-xfce-keys` 연동·재로그인 사용자 선택 유지를 확인하고, 기존 `~/.config/xfce4` 폴더+패널 파일 없음 보완(C31)과 검증 강화(A29)를 반영했으며 C31 훅 재배포·실기 확인과 비공개 28단계 반영이 남았다. D33 갱신: A30 안전 보강, 보완 훅 노트북 배포·기존 폴더/표식 보존(B34·B35), B35의 P1 단축키 경합을 C32의 시작 전 `false` 사전 삽입으로 수정한 것을 반영했고, C32 훅 재배포·반복 첫 로그인 확인·화면/물리 키/소리·비공개 28단계 반영이 남았다. D34 갱신: A31의 중복 치환 방지·시스템 서비스 조회 검증과 B36의 최신 훅 배포·깨끗한 홈 첫 로그인 3회 `false`·일반 사용자 `triggerhappy` active를 확인했고, triggerhappy가 첫 로그인 시점에 아직 시작 전인 경우의 경합·화면/물리 키/소리·비공개 28단계 반영이 남았다. D35 갱신: 사이드 문서 가독성 커밋 `7c27048`을 fast-forward 반영하고 D35 보고서를 `862edbc`로 푸시했다. D36 갱신: A32가 LTE 회전 기준을 '데이터 200행 또는 64 KiB'로 통일하고 README·PLAN의 오래된 Xfce 재로그인 미확인 표현을 B33·B36 결과에 맞췄다. B37이 비공개 27·28단계와 25단계 `gbgo-modload`를 공개 `build-lib.sh` 함수·파일 29개로 동기화(원본 8개 `backup-20270102` 백업)하고 오버레이 모의 실행 25 1회·28 2회 종료 코드 0, 공개 `verify-rootfs.sh` 실패 22→9를 확인했으며 남은 9개는 SSH 호스트 키·`gbgo-diag` 마스킹·`venus_core` 차단·zram·키보드 규칙·데스크톱 구성·ps8743 DKMS·ESP 기본 항목·내장 ESP 패키지 해시로 범위 밖이다. C33이 루트FS 절대 대상 심볼릭 링크를 호스트 기준으로 해석하던 오탐 6종(`부팅 지뢰 제거`, Xfce 부분 설치, `venus`, `cmp` 대상 5개, `lid_alone`, `bt_addr_disabled`)을 수정하고 회귀 시험·변이 6개를 추가해 전체 365개 시험(건너뜀 0)·변이 패턴 218개 유일 일치를 확인했다. 실제 25→28 재빌드(apt·DKMS·initramfs·이미지 생성, WSL `/mnt/e` 마운트 필요)와 비공개 `tmp/verify-rootfs.sh`의 옛 `HandleLidSwitch=ignore` 기대 조정, 부팅 지뢰 비활성화 결정이 남았다.)
2. **실기 미검증 영역**:
   - **Phase 0**: 실제 USB 원시 기록·ESP 교체/복구·1회 부팅, 실제 저장소 기반 arm64 chroot 전체 빌드, 새 이미지 첫 부팅 SSH 호스트 키 생성·유지.
   - **Phase 1~2**: 물리 밝기/Fn+F9/음량 키·Waybar 표시·재부팅 직후 `crd`/`desktop` preload 대기·안내(서비스·잠금/완료 표식은 확인), CRD 실제 화면 조작·복귀, BQ25710 히스테리시스·워치독 만료·수정 `IIN_DPM` 드라이버 배포 뒤 1.8 A 보고(완료)·80% 아래 재충전·어댑터 연결/분리·I2C 오류 복구·배터리 부팅 후 `IIN_HOST` 500 mA 고정 여부, S2MM005/PS8743 양방향 연결·실제 인터럽트.
   - **Phase 3**: 원격 LightDM greeter 기동·중지는 프로세스·로그 기준으로 확인(35초, Xorg `eDP-1` 1920x1080·`glamor` FD618·`libinput`, 재시작 0회, 중지 뒤 `lightdm` inactive이나 `tty7` 잔류로 `sudo chvt 1` 필요). 임시 자동 로그인으로 Xfce X11 세션을 44초 관찰해 X11 seat0 VT7·재시작 0회·`FD618` 하드웨어 가속·1920x1080 60 Hz·`fcitx5` 1개(그룹 `Default`)·기존 `profile`/`config` 유지·기본 sink·`gbgo-xfce-keys` 자동 실행·로그아웃 3초 내 greeter 복귀를 확인했고 임시 autologin 설정을 삭제해 `lightdm` inactive·`multi-user.target`·tty1로 원복했다(생성 설정은 `/var/backups/gbgo-xfce-session-test-20270101/created/`). 실제 화면 표시·키보드(`libinput`)/터치패드·계정 암호 로그인·VT 전환 키·한영 전환(GTK·Chromium·Qt5·Qt6·실제 키 값)·소리 듣기·물리 키·덮개 닫기 절전/복귀(새 정책은 2027-01-02 재부팅 후 `suspend/suspend/ignore` 적용 확인, 덮개를 닫으면 절전하므로 복귀 시험 전까지 열어 둠)·`crd`/`desktop`은 실기 미확인이며, 재로그인 때 패널 크기·음량 단축키 설정 유지는 확인했고(B33) `fcitx5` 설정 유지는 미확인이며, 공개 `gbgo-modload` 실기 배포 및 재부팅 후 `Master` 미부활·음량 유지·귀로 듣기·헤드폰 삽입/제거·Xfce 단축키 중복·브라우저 소리, `s2idle` 소모·`fw_devlink.sync_state=timeout deferred_probe_timeout=120` 1회 부팅 시험·패널 GPIO 2/72·USB-C PS8743B 포트 매핑·Venus V4L2 M2M 디코딩·Bluetooth `gbgo-bt-addr` 주소 없는 어댑터 활성화·스캔·페어링·재부팅 유지(노트북은 DT `local-bd-address`로 불필요)·Xfce 키 기본값(`gbgo-xfce-keys` 실기 배포·격리 `xfconfd`·Xfce 세션 자동 실행 확인, 플러그인 추가 뒤 재로그인·F6/F7/F8·F2/F3 동작·패널/Waybar 표시 미확인)·Xfce 기본 패널 PulseAudio 플러그인(소유자 결정 반영 공개 `xfce4-panel.xml`·`66gbgo-xfce-panel`·`install_xfce_panel` 구현, `verify-rootfs.sh`가 `xfce4-panel`·`pulseaudio.desktop`·arm64 `libpulseaudio-plugin.so`의 일반 파일·비어 있지 않음·실제 경로 검사, 2027-01-02 노트북 배포·원격 2회 로그인에서 `plugin-19=pulseaudio` 실행·PulseAudio 연결·사용자 `true`/크기 30 재로그인 유지 확인(B33), 보완 훅 배포·기존 `~/.config/xfce4` 폴더/표식 보존(B34·B35), B35에서 플러그인이 시작 시 `true`를 먼저 저장하는 P1 경합을 C32에서 훅의 Xfce 시작 전 `plugin-19/enable-keyboard-shortcuts=false` 사전 삽입으로 수정(triggerhappy 활성·gbgo-volume 실행 가능 시, 기존 패널 파일 보존), C32·A31 훅 배포·깨끗한 홈 첫 로그인 3회 `false`(플러그인/키 도구 선후 무관)·일반 사용자 `triggerhappy` active·X11/`FD618`·`fcitx5` 1개·실패 유닛 0 확인(B36), 첫 로그인 때 `triggerhappy`가 아직 시작 전이면 경합이 남을 수 있어 그래픽 로그인 기본 전환 시 재확인 필요·실제 화면 음량 아이콘·클릭/스크롤·물리 키·소리 듣기 미확인, 기존 패널에 플러그인 수동 추가 시 `true` 자동 해제 불가 한계).
   - **Phase 4**: 유효 USIM·APN 설정 뒤 LTE 데이터 연결 및 `gbgo-lte-status` 종료 코드 0(IP·경로·DNS)·Wi-Fi 끈 상태 통신·재연결·절전 복귀·재부팅·`DOG detects stalled initialization` 재발 대조. 확장 `gbgo-lte-status` 이력 요약은 2027-01-01 노트북 배포·이번 부팅 1회 대조를 마쳤다(root: 정지 오류 1회 80.3초·0.5초 뒤 복구, IPA 30.5초·모뎀 모듈 31.7초·기동 41.4초·`rmtfs` 2회, 일반 사용자: 커널 로그 권한 없어 확정 불가). `--save`·`gbgo-lte-history.timer`(부팅 2분 뒤·15분 주기, root `0600` `/var/log/gbgo/lte-history.tsv`, 익명 태그, 게시 두 파일 합 최대 128 KiB·손상 TSV 저장 중단·오래 켠 부팅 횟수 최솟값)는 2027-01-01 노트북 배포·첫 기록·중복 방지·타이머 enabled·active를 확인했고, 저장 이력 조회(`--saved`·권한별 조회·15분 자동 실행 1회)는 2027-01-01 실기에서 확인했다(B28). 이후 조회 권한·중복 태그 마지막 유효 행(A27)과 회전본 `.1`→현재 파일을 엄격 검증해 최근 최대 5부팅을 합산하는 버전(C28)에 공유/배타 최대 3초 대기 잠금과 성공 후 출력(A28·B29)을 더해 노트북에 배포했고, 권한별 종료 코드(일반 사용자 1·root `--saved` 0)·식별자 미출력·수동 실행 1행 유지·타이머 enabled·active·잠금 경합 대기/3초 초과 종료 코드 1을 실기에서 확인했다(B29). 일반 사용자는 `0755` 디렉터리에서 잠금을 시도하지 않는다. 새 도구로 도는 15분 주기 자동 실행은 2027-01-01 1회 성공(23:35:29, B30)했고, 2027-01-02 재부팅 뒤 타이머가 부팅 125.9초에 자동 실행돼 이전 행을 유지한 채 새 행을 추가해 2부팅이 됐으며 root `--saved` 2부팅·일반 사용자 권한 없음·식별자 0건을 확인했다(B32). 이번 부팅 모뎀 정지 오류는 0회(직전 부팅 1회)였고 원인 차이는 미확인이다. 실제 회전·회전본 합산·로그 용량과 여러 부팅의 오류·복구·초기화 시각 대조가 남아 있다. 원격 재부팅은 Windows 업데이트 정체(`TiWorker`)로 60분 넘게 멈출 수 있어 사전 확인·`TiWorker` 종료 강제 재시작 사례와 다음 Windows 부팅 시 업데이트 재개 가능성(소유자 결정 대기)을 기록했다.
