# Galaxy Book Go LTE 개발 계획

Debian ARM64 기반 하나를 공유하고 사용 목적에 따라 세션을 선택한다. 개인용은 텍스트 콘솔(CUI)로 부팅하고, 일반 사용자용은 기기에서 직접 쓰는 그래픽 데스크톱을 제공한다.

[기존 실기 기록과 구현 현황](README.md#구현과-진행-상황)은 README에 정리했다. 아래 단계는 앞으로 구현하거나 다시 검증할 목표다.

## Phase 0 — USB 기록, ESP 복구와 빌드 안전

1. **USB 기록 전** 대상 고유 ID를 다시 확인하고 입력 이미지의 해제 길이와 SHA-256을 첫 쓰기 전에 검증한다.
2. **커널 갱신 전** ESP 공간을 먼저 검사하고 커널·initrd 쌍을 모두 검증한 뒤 전환한다. 공간 부족과 중단 시 기존 쌍을 보존하는지 시험한다.
3. **이미지 재생성 전** 잔류 마운트가 있으면 삭제를 중단하고, 루트 생성·initramfs·파일시스템 검사·압축·검증 실패가 종료 코드에 반영되도록 한다. 패키지 버전과 스냅샷 생성 절차를 기록한다.

## Phase 1 — 실기 기본 동작

충전기 워치독 설정 실패와 시험용 PD 드라이버의 IRQ 해제 순서를 점검한 뒤 기기별 동작을 검증한다. Galaxy Book Go LTE에서 CUI로 부팅한 뒤 키보드와 터치패드 입력, Wi-Fi 연결과 재연결, 충전기 연결·분리 및 충전 상한 동작을 확인한다.

## Phase 2 — 개인용 원격 접속 클라이언트

GBGO에서 다른 PC나 기기를 제어하는 용도로만 원격 접속을 지원한다. 다음 흐름을 ARM64 실기에서 검증할 예정이다.

1. CUI에서 필요할 때만 최소 그래픽 세션을 시작한다.
2. Chromium에서 Chrome Remote Desktop 웹 클라이언트를 열고 다른 기기에 접속해 화면을 보며 키보드와 포인터로 실제 조작한다.
3. 원격 작업을 마치고 클라이언트를 닫으면 그래픽 세션도 종료되고 원래 CUI로 돌아오는지 확인한다.

다른 기기가 GBGO에 접속할 수 있도록 하는 호스트 기능, 원격 서버, 수신 데몬과 그 검증은 개발 범위에서 제외한다.

## Phase 3 — 일반 사용자용 로컬 데스크톱

LightDM으로 로그인해 Xfce를 사용하는 경량 데스크톱을 제공한다. 원격 접속 없이 로컬에서 그래픽 가속, 오디오 출력 전환, 한글 입력, 절전과 복귀를 확인한다.

## Phase 4 — LTE

유효한 USIM으로 이동통신망 등록과 데이터 연결을 확인한다. Wi-Fi를 끈 상태에서 LTE로 통신하고 연결이 끊긴 뒤 다시 접속할 수 있는지 검증한다.

## 확인된 문제와 보류한 일

이 작업은 리눅스 커널에 제출하지 않고 이 저장소에서만 유지한다. 가져다 쓰기 전에 아래 문제를 먼저 확인하기 바란다. 아직 고치지 않은 것들이다.

- **USB QMP PHY 전원**: [기본 DTS](dts/sc7180-samsung-galaxy-book-go-lte.dts)의 `vdda-phy`와 `vdda-pll`이 상류 sc7180 보드와 반대로 연결돼 있다. 실기 확인과 함께 고칠 예정이다.
- **화면 GPIO**: 화면은 나오지만, 브리지에 쓰는 GPIO 19·22·51은 이 기기의 DSDT에서 USB-C 입력이고 20은 오디오 소유다. 올바른 핀은 아직 모른다. 패널 전원으로 적은 GPIO 72도 백라이트용일 가능성이 있다.
- **USB-C PD 시험용 DTS**: [시험용 DTS](dts/sc7180-samsung-galaxy-book-go-lte-usbc-test.dts)는 SuperSpeed 스위치를 PD 컨트롤러 두 개 가운데 다른 쪽에 연결했을 가능성이 높다. 좌우 포트 이름도 바뀌었을 수 있다. 포트에 직접 꽂아 확인한 뒤 고친다.
- **실기 시험**: 실기 기록은 `clk_ignore_unused pd_ignore_unused`를 켠 Debian `7.3.4`에서 나온 것이다. 두 인자 없이 부팅되는지, 상류 커널에서 동작하는지, 인터커넥트 `get_bw` 우회가 필요한지는 확인하지 않았다. 기기를 직접 만질 수 있을 때 다시 시험한다.

## 보드 DTS의 출처

- 레귤레이터와 USB PHY 설정: 상류 `sc7180-acer-aspire1.dts`
- UFS, microSD, 키보드, 터치패드 노드: [hexdump0815의 Galaxy Book Go 초안](https://github.com/hexdump0815/linux-mainline-qcom-kernel/blob/main/misc.qc7/misc/sc7180-samsung-galaxy-book-go.draft)
- 키보드 인터럽트와 덮개 스위치: [xbill9의 linux-arm-adventures](https://github.com/xbill9/linux-arm-adventures)
- LTE용 예약 메모리 주소: 이 기기의 펌웨어 헤더를 분석한 값

사용 조건은 [README의 라이선스 항목](README.md#개발-이력과-라이선스)을 따른다.
