# A21 — preload 설치와 활성화 (2027-01-01)

기준 커밋은 `c434c6f`다. 이번 턴에서는 공개 빌드 경로와 모의 루트만 변경했다. 노트북과 비공개 빌드에는 배포하지 않았다.

## 변경과 근거

- WSL Debian의 `/root/gbgo-build`(rootfs 포함)와 비공개 빌드 자료에서 `gbgo-preload.service` 사본을 찾지 못했다. [새 유닛](../../livebuild/files/gbgo-preload.service)은 스크립트 동작을 바탕으로 정했다. 이 턴에서는 실기 유닛과 같은지 확인하지 못했고, 뒤 B22에서 실기 유닛과 바이트 단위로 같게 교체했다.
- `multi-user.target`이 서비스를 요청하고 로컬 파일시스템 준비 뒤 `/usr/local/sbin/gbgo-preload`를 실행한다. 이 초안은 `Type=exec`, `RemainAfterExit=no`였고, B22에서 실기 유닛인 `Type=oneshot`, `RemainAfterExit=yes`, `Nice=10`, `IOSchedulingClass=best-effort`, `IOSchedulingPriority=6`으로 교체됐다. 완료 여부는 `/run/gbgo-preload.done`, 실행 중 여부는 `.lock`의 배타 잠금으로 확인한다.
- `livebuild/build-lib.sh`의 `install_preload`를 `10-rootfs.sh.example`(Xfce 선택 무관)과 `28-xfce.sh.example`(기존 루트)에서 호출한다. root 소유로 실행 파일 5개(preload, 대기 도구, 브라우저, crd, desktop)는 0755, CRD XML과 유닛은 0644로 설치한다. `systemctl --root=… enable`만 실행하므로 빌드 중 서비스 시작과 28단계의 `policy-rc.d` 변경은 없다.
- `scripts/verify-rootfs.sh`의 기존 검사는 유닛 내용과 활성화 링크의 정확한 대상을 확인하지 않았다. 이제 설치 목록 7개의 원본·소유자·권한과 flock 실행 권한, `multi-user.target.wants/gbgo-preload.service`에서 `/etc/systemd/system/gbgo-preload.service`로 가는 절대 링크를 확인한다. 다른 대상을 가리키는 기존 링크는 설치 때도 거부한다.

## 검사

- `tests/test_build.py`를 먼저 수정해 기존 10·28단계의 링크 누락과 설치 함수 부재를 재현했다. 수정 후 반복 설치, 누락·변조·권한 오류, 잘못된 링크와 외부 경로 쓰기 거부를 모의 루트에서 확인했다. 임시 루트에서 실제 유닛과 스크립트로 `systemd-analyze verify`도 통과했다.
- `python tests/mutants.py "preload 설치"`에서 원본 비교 생략, 잘못된 링크 허용, 기존 루트 설치 생략을 모두 검출했다(3/3).
- `GBGO_TEST_STRICT=1 sh scripts/test.sh` 320개 통과, 건너뜀 0개(빌드 59, ESP 8, 드라이버 8, 사용자 공간 21, USB 기록 53, ESP 교체·복구 171). `git diff --check`도 통과했다.

## 다음 턴과 D 문서 대조

- 비공개 재빌드에서는 10단계를 건너뛰어도 실행되는 기기 설정 단계에 같은 함수를 연결해야 한다. 나중 단계가 예전 사본을 덮어쓰지 않는지 확인한다. 이 함수는 labwc·Chromium 등 실행 의존 패키지를 설치하지 않는다.
- B가 실기의 `systemctl cat gbgo-preload.service`와 활성화 링크를 공개본과 대조하고, 배포 후 재부팅 직후 CUI 로그인 시점, 서비스 종료 결과, 잠금·완료 표식, `crd`·`desktop` 대기와 실제 실행을 확인한다. 적재 중 상한은 60초, 잠금이 없거나 풀린 상태는 2초다.
- `PLAN.md`와 `README.md`에는 공개 설치 단계와 남은 검증을 구분했다. D는 기존 네 스크립트의 실기 배포 기록과 이번 신규 유닛의 검증 상태를 따로 유지하고 B의 확인 결과만 추가한다. 기존 전체 검수 보고서는 변경하지 않았다.

## D22 정합

- B22 결과에 맞춰 `PLAN.md`·`README.md`에 공개 유닛이 실기 유닛과 같고 설치 7개 파일의 해시·권한이 실기와 일치함을 반영했다. 비공개 25·28단계 반영과 재부팅 뒤 새 스크립트의 실기 확인은 남은 일로 적었다.
- `docs/reviews/2027-01-01-full-audit.md`의 비공개 빌드 미통합 항목에도 공개 preload 설치·검사 완료 상태를 덧붙였다.
