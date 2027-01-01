# D27 — 여섯 번째 문서 정합과 취합 (2027-01-01)

기준 커밋은 `5548f71`이고 같은 워크트리의 A26·B27·C27 미커밋 변경을 한 커밋으로 취합했다. 공개 문서·코드·시험·보고서만 커밋했고 노트북 원격 조작, 비공개 파일 수정, `dts/build-out/` 커밋은 하지 않았다.

## 검토 결과

- A26·B27·C27 보고서와 실제 diff·`PLAN.md`·`README.md`·`scripts/verify-rootfs.sh`·시험을 대조했다. `gbgo-lte-status`는 기본 실행의 현재 상태 요약과 종료 코드 0/1/2/64를 유지하고, 기본 출력 끝과 `--saved` 단독 옵션은 `saved_history`를 통해 root `0600` 이력을 읽기 전용으로 요약한다. `saved_history`의 실패는 `unread`·`off`를 바꾸지 않는다.
- 저장 로직은 상위 경로·디렉터리·파일의 링크와 소유·권한을 검사하고, 디렉터리 `flock`으로 동시 저장을 막으며, 기존 TSV의 헤더·13열·허용 값·연속 숫자·행 수·64 KiB를 검증한다. 게시한 두 파일의 합 최대 128 KiB(임시 파일 별도), 같은 부팅 행 제자리 갱신과 저널에서 밀려난 오류의 기존 값 유지(오래 켠 부팅 횟수는 최솟값), 새 행을 포함한 용량 판정과 회전 실패 시 이전 회전본 복구를 확인했다.
- `saved_history`는 64 KiB 상한·root `0600`·단일 링크를 검사하고, 13열·`b-XXXX-XXXX` 태그·UTC 시각·허용 상태·4자리 제한 값만 통과시킨다. 손상 행은 개수만 세고 원문을 출력하지 않으며 최근 최대 5부팅만 표시한다. 일반 사용자에게는 `확정할 수 없음 (읽기 권한 없음)`을 표시한다. 합성 식별자·긴 숫자 시험과 변이로 확인했다.
- `verify-rootfs.sh`는 세 파일의 내용·소유자·권한과 타이머 활성 링크, 링크 부모 경로까지 검사하며 유닛 파일은 `gbgo-lte-status --save` oneshot·`OnBootSec=2min`·`OnUnitActiveSec=15min`·`AccuracySec=1min`·`WantedBy=timers.target`과 일치한다.
- 변이 확인 중 시험 하네스 문제를 하나 찾아 고쳤다. C27의 `saved_history` 권한 검사 때문에 0600 권한 생략 변이가 여러 시험을 함께 실패시키고, `scripts/test.sh`가 로그 마지막 60줄만 출력해 `test_save_format_dedup_and_multiboot`의 `FAIL` 줄이 잘려 변이 도구가 놓침으로 오판했다. 실패한 시험의 `FAIL:`·`ERROR:` 머리글을 마지막 60줄 앞에 항상 출력하도록 `scripts/test.sh`를 최소 수정했고, `LTE 이력` 변이 19/19 검출을 확인했다.
- diff·새 보고서·코드에서 비밀번호·키·실제 MAC·개인정보·빌드 PC 정보를 검사했고 실제 값은 없었다. B27 보고서의 sha256은 공개 파일 해시다.
- `dts/build-out/`은 기존 산출물을 그대로 두었고 `.gitignore` 제외 규칙으로 추적되지 않는다.

## 문서 정합

- `PLAN.md` Phase 4 3번에 128 KiB가 게시한 두 파일의 합이고 임시 파일 공간은 별도라는 점, 형식이 잘못된 기존 TSV는 회전·덮어쓰지 않고 저장을 중단한다는 점, 같은 부팅의 밀려난 오류 보존과 오래 켠 부팅 횟수 최솟값, 손상 줄은 개수만 표시, `--save`·타이머 배포(enabled·active, 첫 기록·중복 방지, root `0600` 1행)와 저장 이력 요약·15분 자동 실행·재부팅 뒤 누적·실제 회전 실기 미확인을 정합했다.
- `PLAN.md` 확인된 문제와 보류한 일의 LTE 항목에 B26/B27 실기 확인, 타이머 enabled·active, 저장 이력 요약의 일반 사용자 권한 없음 표시, 남은 실기 항목과 비공개 28단계 `install_lte_history "$R"` 반영을 갱신했다.
- `README.md` 기존 실기 기록에 B27 배포·첫 기록·타이머 enabled·active를, 시험 단계 표에 저장 이력 요약 배포·실제 출력·15분 자동 실행·재부팅 뒤 타이머와 이전 행 유지·여러 부팅 누적·실제 회전·로그 용량을 반영했다. 선택 설치 예제에 게시 파일 기준 128 KiB·손상 TSV 저장 중단·`--saved` 요약·손상 행 개수만·일반 사용자 권한 없음을 적었다.
- `docs/reviews/2027-01-01-full-audit.md`의 비공개 빌드 미통합·Phase 4 항목에 D27 갱신과 B27 배포·C27 저장 이력 요약의 실기 상태를 반영했다.
- A26 보고서에 D27 정합 절을 추가하고 B27·C27 보고서의 D 반영 항목을 완료 상태로 갱신했다.

## 검사

- `GBGO_TEST_STRICT=1 sh scripts/test.sh`: `test.sh: OK (건너뜀 0)` (build 62, esp 8, drivers 8, userspace 51, flash 53, setup-* 13개 스위트 171개, 총 353개 통과).
- `python tests/mutants.py "LTE 이력"`: 결함 19개 중 검출 19개, 놓침 0개.
- `python tests/mutants.py "저장 이력"`: 결함 5개 중 검출 5개, 놓침 0개.
- `git diff --check`: 통과.

## 남은 위험

- 비공개 25·28단계에 `install_preload`·`install_fcitx5_profile`·`install_bt_addr`·`install_xfce_keys`·`install_lte_history` 반영이 필요하며, 반영 전에는 기존 루트 재빌드에서 `verify-rootfs.sh` 검사가 실패할 수 있다.
- 업데이트된 C27 `gbgo-lte-status`의 노트북 배포와 실제 저장 이력 요약 출력, 15분 주기 자동 실행, 재부팅 뒤 타이머·이전 행 유지·여러 부팅 누적·실제 회전·로그 용량 확인은 실기 미확인이다.
- Xfce 첫 로그인·키 동작·패널/Waybar 표시, BQ25710 80% 아래 재충전·I2C 오류 복구·`IIN_HOST`, Bluetooth 주소 없는 어댑터 활성화, fcitx5·preload 재부팅 실기, `s2idle`/`fw_devlink`, 패널 GPIO, Venus, USB-C PS8743B 매핑은 기존대로 실기 미확인이다.
