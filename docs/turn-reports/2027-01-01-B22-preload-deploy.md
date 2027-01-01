# B22 — preload 실기 대조 (2027-01-01)

기준 커밋은 `c434c6f`이고 A21의 미커밋 변경 위에서 작업했다. 공개 유닛을 실기에서 쓰는 유닛으로 교체했다. 그 결과 `install_preload`가 설치하는 7개 파일이 모두 실기와 같아져 노트북에는 배포하지 않았다. 따라서 백업이나 원복도 없다.

## A21 검토와 수정

- **유닛 불일치(수정함)** — A21은 실기 사본 없이 `Type=exec`, `RemainAfterExit=no`로 추론했다. 실기 유닛은 `Type=oneshot`, `RemainAfterExit=yes`이고 `Nice=10`, `IOSchedulingClass=best-effort`, `IOSchedulingPriority=6`으로 우선순위를 낮춘다. A21 유닛은 이 우선순위가 없어 부팅 중 다른 서비스와 같은 순위로 디스크를 읽는다. 또 정상 종료 뒤 `inactive`가 되어 실기와 상태 표시가 다르다. `livebuild/files/gbgo-preload.service`를 실기 파일과 바이트 단위로 같게 바꿨다.
- **시험(수정함)** — `tests/test_build.py`의 `test_preload_set`이 `Type=exec`를 요구하고 있었다. 실기 유닛의 순서, 종류, 상태 유지, 우선순위, 실행 경로, 활성화 대상을 확인하도록 바꿨고, A21 유닛에서 `'Type=oneshot' not found`로 실패하는 것을 먼저 확인했다.
- `install_preload`의 파일 목록, 대상 경로, 권한, 소유자, 반복 설치, 링크 거부, 오프라인 활성화와 `verify-rootfs.sh` 검사에서는 고칠 결함을 찾지 못했다.

## `oneshot`이 로그인을 막는지

막지 않는다. A21이 `Type=exec`를 고른 이유가 로그인 지연이었으므로 이번 부팅 기록으로 확인했다. 시각은 부팅 뒤 경과 시간이다.

| 항목 | 시각 |
|---|---|
| preload 시작 | 21.0초 |
| `getty@tty1` 활성 | 26.9초 |
| `ssh` 활성 | 28.6초 |
| preload 종료(성공) | 52.4초 |
| `gbgo-modload` 종료 | 104.61초 |
| `multi-user.target` 도달 | 104.62초 |

`getty@tty1`과 `ssh`는 preload가 끝나기 전에 떴고 둘의 `After=`에도 preload가 없다. `multi-user.target`은 preload도 기다리지만, 이번 부팅에서 마지막까지 기다린 것은 `gbgo-modload`다. `TimeoutStartUSec=infinity`이므로 preload가 멈추면 `multi-user.target` 도달은 늦어질 수 있다.

## 실기 대조 (읽기 전용)

7개 모두 root 소유이며 공개 파일과 sha256이 같다.

| 실기 경로 | 권한 | sha256 앞 16자리 |
|---|---|---|
| `/usr/local/sbin/gbgo-preload` | 755 | `868444015a4a2082` |
| `/usr/local/bin/gbgo-preload-wait` | 755 | `0e802b29da1835f6` |
| `/usr/local/bin/gbgo-browser` | 755 | `2f906013f8e6b629` |
| `/usr/local/bin/crd` | 755 | `701960a4f19be9d5` |
| `/usr/local/bin/desktop` | 755 | `1538248455a51f55` |
| `/usr/local/share/gbgo/labwc-crd.xml` | 644 | `a63f3a50acd261dd` |
| `/etc/systemd/system/gbgo-preload.service` | 644 | `2b70dd11099500b0` |

- 활성화 링크는 `multi-user.target.wants/gbgo-preload.service`에서 `/etc/systemd/system/gbgo-preload.service`로 가는 절대 링크로, `verify-rootfs.sh`가 요구하는 대상과 같다. 드롭인은 없다.
- 실기에서 `systemd-analyze verify`가 통과했다(종료 코드 0).
- 서비스는 `enabled`, `active (exited)`, 결과 `success`다. `/run/gbgo-preload.done`은 있고 `/run/gbgo-preload.lock`은 없다. 현재 스크립트는 이번 부팅 뒤에 설치했으므로, 이 부팅에서 실행된 것은 잠금을 쓰지 않는 이전 스크립트다.
- 실패 유닛 0, `ssh`·`getty@tty1` 활성, 외부 전원 연결, 배터리 85%. ESP 파일 전체의 통합 해시는 앞선 오디오 배포 때와 같다. 서비스 시작·재시작과 재부팅은 하지 않았다.

## 검사

- `GBGO_TEST_STRICT=1 sh scripts/test.sh` 전체 통과, 건너뜀 0(빌드 59, ESP 8, 드라이버 8, 사용자 공간 21, USB 기록 53, ESP 교체·복구 시험 실패 0).
- `python tests/mutants.py "preload 설치"` 3개 모두 검출. 다른 변이는 돌리지 않았다.
- `git diff --check` 통과.

## 남은 실기 확인

- 재부팅 뒤 새 스크립트가 잠금과 완료 표식을 만들고 서비스가 성공으로 끝나는지.
- 재부팅 직후 CUI 로그인 시점이 위 기록과 비슷한지.
- 적재 중에 `crd`·`desktop`을 실행했을 때 완료까지 기다리는지, 60초 초과와 2초 미실행 안내가 나오는지. 지금까지는 임시 폴더 사본으로만 확인했다.
- 비공개 재빌드에 `install_preload` 호출을 넣고, 이후 단계가 예전 사본으로 덮어쓰지 않는지.

## D가 반영할 점 (D22 반영 완료)

- `PLAN.md`의 "preload 비공개 빌드 반영과 부팅 확인" 항목에서 "새 유닛은 실기 사본과 대조하지 못했다"를 "공개 유닛은 실기 유닛과 같고, 7개 파일의 해시·권한도 실기와 일치한다"로 바꾸고 비공개 25·28단계 반영과 재부팅 확인을 남은 일로 적었다. 같은 실기 부팅 수치를 Phase 1 preload 항목에도 넣었다.
- `README.md`의 선택 설치 예제 문단에 공개 유닛·7개 파일 일치와 남은 비공개 반영·재부팅 확인을 적었다.
- A21 보고서에는 B22 교체 사실과 당시 초안임을 표시했다. 현재 유닛의 근거는 이 문서를 따른다.
