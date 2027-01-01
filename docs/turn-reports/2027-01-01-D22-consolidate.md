# D22 — 문서 정합과 취합 (2027-01-01)

기준 커밋은 `c434c6f`이고 같은 워크트리의 A21·B22·C22 미커밋 변경을 한 커밋으로 취합했다. 공개 문서·코드·시험·보고서만 커밋했고 노트북 원격 조작, 비공개 파일 수정, `dts/build-out/` 커밋은 하지 않았다.

## 검토 결과

- A21·B22·C22 보고서와 실제 diff·`PLAN.md`·`README.md`를 대조했다. 코드·시험·검사 스크립트가 서로 모순되는 부분은 없었다.
- A21 초안의 `Type=exec`·`RemainAfterExit=no`와 "실기 유닛과 같은지 미확인" 서술은 B22 교체 사실을 보고서에 표시하고 `PLAN.md`·`README.md`를 실기 일치 상태로 갱신했다.
- `livebuild/files/fcitx5/profile`, `livebuild/files/fcitx5/65gbgo-fcitx5-profile`, `livebuild/files/gbgo-preload.service`와 새·수정 보고서의 비밀번호·키·기기 MAC·개인정보·빌드 PC 정보를 검사했고 해당 내용은 없었다. B22 보고서의 sha256 앞 16자리는 공개 파일 해시다.
- `dts/build-out/`의 `.dtso` 2개와 `.dtb` 4개는 기존 산출물 그대로 두었고, `.gitignore`에 `/dts/build-out/`을 추가해 추적 대상에서 제외했다.

## 문서 정합

- `PLAN.md` Phase 1 preload 항목에 설치 7개 파일의 원본·소유자·권한·활성 링크 검사와 B22 실기 부팅 시각을 반영했다.
- `PLAN.md` Phase 3 3번·5번과 `README.md` 선택 설치 예제·시험 단계에 공개 초기 한글 프로필·Xsession 훅·`install_fcitx5_profile`·`verify-rootfs.sh` 검사·시험 완료를 반영하고, 실기 미확인 항목(첫 로그인 `fcitx5` 단일 자동 시작, GTK·Chromium·Qt5·Qt6 한영 전환, 기존 사용자 설정 보존, `gbgo-desktop` 비회귀)을 적었다.
- `PLAN.md` 확인된 문제와 보류한 일의 preload 항목을 "공개 유닛은 실기 유닛과 같고 7개 파일 해시·권한도 실기와 일치, 비공개 25·28단계 반영과 재부팅 뒤 새 잠금·완료 표식 스크립트 실기 확인 남음"으로 갱신하고, fcitx5 초기 프로필 항목을 추가해 비공개 28단계 반영 필요를 적었다.
- `README.md` 선택 설치 예제에 preload 7개 파일 일치·남은 확인과 `install_fcitx5_profile` 설치 파일을 적었다.
- `docs/reviews/2027-01-01-full-audit.md`의 비공개 빌드 미통합·Phase 3 실기 미검증 문구에 공개 구현 상태와 fcitx5 초기 프로필 반영을 덧붙였다.
- A21·B22·C22 보고서에 D22 정합 절을 추가해 현재 문서와 일치시켰다.

## 검사

- `GBGO_TEST_STRICT=1 sh scripts/test.sh`: `test.sh: OK (건너뜀 0)` (build 60, esp 8, drivers 8, userspace 22, flash 53, setup-* 13개 스위트 실패 0).
- `python tests/mutants.py fcitx5`: 결함 4개 중 검출 4개, 놓침 0개.
- `python tests/mutants.py "preload 설치"`: 결함 3개 중 검출 3개, 놓침 0개.
- `git diff --check`: 통과.

## 남은 위험

- 비공개 25·28단계에 `install_preload`와 `install_fcitx5_profile` 반영 전에는 기존 루트 재빌드에서 `verify-rootfs.sh`의 `preload 대기 한 벌`·`fcitx5 초기 프로필` 검사가 실패한다.
- 재부팅 뒤 새 preload 스크립트의 잠금·완료 표식과 `crd`·`desktop` 대기·시간 초과 안내, Xfce 첫 로그인 `fcitx5` 단일 자동 시작·앱별 한영 전환·기존 설정 보존·`gbgo-desktop` 비회귀는 실기 미확인이다.
