# D26 — 다섯 번째 문서 정합과 취합 (2027-01-01)

기준 커밋은 `7908d71`이고 같은 워크트리의 A25·B26·C26 미커밋 변경을 한 커밋으로 취합했다. 공개 문서·코드·시험·보고서만 커밋했고 노트북 원격 조작, 비공개 파일 수정, `dts/build-out/` 커밋은 하지 않았다.

## 검토 결과

- A25·B26·C26 보고서와 실제 diff·`PLAN.md`·`README.md`·`scripts/verify-rootfs.sh`·시험을 대조했다. `gbgo-lte-status`는 기본 실행의 출력·종료 코드 0/1/2/64를 유지하고 `--save`만 root로 동작하며, `gbgo-lte-history.service`는 `ExecStart=/usr/local/bin/gbgo-lte-status --save` oneshot, `.timer`는 `OnBootSec=2min`·`OnUnitActiveSec=15min`·`AccuracySec=1min`·`WantedBy=timers.target`이다.
- `install_lte_history`는 `gbgo-lte-status`(0755)·`gbgo-lte-history.service`(0644)·`gbgo-lte-history.timer`(0644)를 root 소유로 설치하고 타이머를 `timers.target.wants`에 활성화한다. `verify-rootfs.sh`의 `LTE 이력 타이머 한 벌`이 세 파일의 원본·소유자·권한과 활성 링크 대상을 검사한다.
- 이력 저장은 `/proc/sys/kernel/random/boot_id`를 도메인 분리 SHA-256 앞 8자리 `b-XXXX-XXXX`로 익명화하고, `/var/log/gbgo/lte-history.tsv`를 root `0600`·임시 파일 원자 교체·같은 부팅 제자리 갱신·200행/64 KiB 초과 시 `.1` 회전(최대 약 128 KiB)으로 기록한다. 심볼릭 링크 거부와 해제·실패 시 정리를 시험으로 확인했다.
- 정지 오류는 `4080000.remoteproc`(MPSS)의 DOG 문구만 집계하고 다른 DSP·장치명 없는 줄은 세지 않으며, 단계 파일은 마지막 `modload start` 이후만 읽는다. 출력·저장 모두 고정 패턴과 4자리 제한 숫자·익명 태그만 써 로그 원문·식별자·IP·MAC·5자리 이상 숫자가 나가지 않는다. `tests/test_userspace.py`의 합성 식별자·긴 숫자 시험과 변이로 확인했다.
- diff·새 보고서·신규 유닛에서 비밀번호·키·실제 MAC·개인정보·빌드 PC 정보를 검사했고 실제 값은 없었다. B25/B26 보고서의 sha256은 공개 파일 해시다.
- `dts/build-out/`은 기존 산출물을 그대로 두었고 `.gitignore` 제외 규칙으로 추적되지 않는다.

## 문서 정합

- `PLAN.md` Phase 4 3번에 MPSS 한정 DOG 집계·마지막 `modload start` 이후 성공 적재 기준, `--save`·`gbgo-lte-history.service`·`.timer`(2분 뒤·15분 주기), root `0600` 파일·익명 태그·제자리 갱신·200행/64 KiB 회전, `verify-rootfs.sh` 검사, 실기 미확인(`--save`·타이머 배포·여러 부팅 누적)을 정리했다.
- `PLAN.md` Phase 4에 **실기 이력 요약 확인** 항목을 추가해 2027-01-01 확장본 배포·해시 일치·백업 경로, root의 정지 오류 1회(80.3초, 0.5초 뒤 복구)·IPA 30.5초·모뎀 모듈 31.7초·모뎀 기동 41.4초·`rmtfs` 2회 대조, 일반 사용자의 커널 로그 권한 부재로 `확정할 수 없음`, 16개 식별자·주소 대조 0건, 정지 오류가 1회 이상이면 기타 크래시 미표시, `/run` 저널·`stages.txt`가 재부팅 시 사라짐을 적었다. 실기 확인 남음에서 완료된 1회 대조를 빼고 여러 부팅 대조·`--save`·타이머 배포·재부팅 후 파일 유지·로그 용량을 남겼다.
- `PLAN.md` 확인된 문제와 보류한 일의 LTE 항목을 `--save`·타이머 공개 구현·기본 활성·root `0600`·회전·비공개 28단계 `install_lte_history` 반영 필요·노트북 배포·여러 부팅 누적·재부팅 후 파일 유지·로그 용량 실기 미확인으로 갱신했다.
- `README.md` 기존 실기 기록에 확장 이력 요약 배포·대조 결과를, 시험 단계 표에 `--save`·타이머 배포·여러 부팅 누적·재부팅 후 파일 유지·로그 용량 확인을 반영하고 완료된 `IIN_DPM` 1.8 A 보고를 남은 항목에서 뺐다.
- `README.md` 선택 설치 예제에 `install_lte_history` 세 파일 권한·타이머 스케줄·`--save` root 전용·익명 태그·회전·`LTE 이력 타이머 한 벌` 검사·비활성화 방법·비공개 28단계 반영 필요·실기 미확인을 적었다.
- `docs/reviews/2027-01-01-full-audit.md`의 비공개 빌드 미통합과 Phase 4 항목에 `install_lte_history`, 실기 1회 대조 완료, `--save`·타이머 실기 미확인을 반영했다.
- A25 보고서에 D26 정합 절을 추가하고 B26·C26 보고서의 D 반영 항목을 완료 상태로 갱신했다.

## 검사

- `GBGO_TEST_STRICT=1 sh scripts/test.sh`: `test.sh: OK (건너뜀 0)` (build 62, esp 8, drivers 8, userspace 43, flash 53, setup-* 13개 스위트 171개, 총 345개 통과).
- `python tests/mutants.py "LTE 이력"`: 결함 11개 중 검출 11개, 놓침 0개.
- `python tests/mutants.py "LTE 주소"`: 결함 1개 중 검출 1개, 놓침 0개.
- `python tests/mutants.py "preload 설치 원본"`: 결함 1개 중 검출 1개, 놓침 0개.
- `git diff --check`: 통과.

## 남은 위험

- 비공개 25·28단계에 `install_preload`·`install_fcitx5_profile`·`install_bt_addr`·`install_xfce_keys`·`install_lte_history` 반영이 필요하며, 반영 전에는 기존 루트 재빌드에서 `verify-rootfs.sh` 검사가 실패할 수 있다.
- `--save`·`gbgo-lte-history.timer`는 실기 미배포이며, 노트북 배포·여러 부팅 누적·재부팅 후 `/var/log/gbgo/lte-history.tsv` 유지·로그 용량 회전·여러 부팅의 오류/복구 시각 대조가 남아 있다.
- Xfce 첫 로그인·키 동작·패널/Waybar 표시, BQ25710 80% 아래 재충전·I2C 오류 복구·`IIN_HOST`, Bluetooth 주소 없는 어댑터 활성화, fcitx5·preload 재부팅 실기, `s2idle`/`fw_devlink`, 패널 GPIO, Venus, USB-C PS8743B 매핑은 기존대로 실기 미확인이다.
