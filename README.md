# ESW_PI_Fighter_97
2026 KAW ESW Term Project

**PI FIGHTER '97** 은 Raspberry Pi 5와 Adafruit 1.3" TFT Bonnet(240×240) 위에서 돌아가는 90년대 아케이드 감성의 1:1 대전 격투게임이다. 플레이어는 CPU 라이벌을 차례로 꺾고 최종 보스 **마감대마왕 데드라인** 에 도전한다.

## 핵심 목표

- **FPS 최적화** : SPI로 연결된 작은 TFT 화면에서 최적화를 하나씩 적용하고, 단계마다 FPS를 측정해 기록한다.
- **프레임 단위 판정** : 판정 로직을 60Hz 고정 틱으로 분리해, 화면 속도와 관계없이 상대 공격의 발생 구간을 끊는 카운터 판정이 정확하게 동작하도록 한다.

## 하드웨어 / 소프트웨어

| 구분 | 내용 |
|---|---|
| 보드 | Raspberry Pi 5 |
| 디스플레이 | Adafruit 1.3" Color TFT Bonnet (ST7789, 240×240, SPI) |
| 입력 | 5방향 조이스틱 + A/B 버튼 (본넷 내장) |
| 언어 | Python 3 (venv) |
| 라이브러리 | Pillow, numpy, adafruit-circuitpython-rgb-display, adafruit-blinka |

Pi 5에서는 venv 안의 `RPi.GPIO` 를 제거하고 Blinka + `lgpio` 조합으로 동작시킨다.

## 조작법

| 입력 | 동작 |
|---|---|
| 조이스틱 ← → | 이동 (상대 반대 방향을 누르고 있으면 가드) |
| 조이스틱 ↑ / ↓ | 점프 / 앉기 |
| A / B | 펀치 / 킥 |
| 커맨드 + A/B | 필살기 (예 : ↓↘→ + A) |
| 게이지 MAX + A+B | 초필살기 |

## 등장 캐릭터

| 캐릭터 | 타입 | 필살기 |
|---|---|---|
| 납땜왕 강철 | 파워형 | 솔더 웨이브 (↓↘→ + A), 오버클럭 어퍼 (→↓↘ + A) |
| 디버거 유나 | 스피드형 | 브레이크포인트 (↓↘→ + B), 스택 오버플로 (← 1초 모으기 → + B) |
| 마감대마왕 데드라인 | 보스 (CPU 전용) | 타임 아웃, F 학점 폭격 |

## 사전 실측 결과 (2026-11-17)

실제 하드웨어에서 대전 장면을 그리며 최적화 단계별 화면 FPS를 측정했다. 판정 로직은 모든 단계에서 60Hz를 유지했다.

| 단계 | 화면 FPS |
|---|---|
| 기준선 : Pillow + `disp.image()`, SPI 24MHz | 19.4 |
| SPI 64MHz | 39.9 |
| numpy로 RGB565 직접 전송 | 45.6 |
| 부분 갱신 (Dirty Rectangle) | **121.8** |
| 전송 스레드 분리 | 38.8 |

121.8FPS 단계에서는 티어링이 보여, 화면 갱신을 60FPS로 제한하고 판정 틱과 맞추는 방식을 적용한다. 측정 코드와 원본 데이터는 [`bench/`](bench/) 에 있다.

## 개발 일정

2026-11-18 ~ 2026-12-08 (3주). 진행 상황은 [Milestones](https://github.com/TomorrowIppo/ESW_PI_Fighter_97/milestones) 와 [Issues](https://github.com/TomorrowIppo/ESW_PI_Fighter_97/issues) 에서 관리한다.

| 마일스톤 | 기간 | 완료 기준 |
|---|---|---|
| M1 · 기본 엔진과 1:1 대전의 뼈대 | 11/18 ~ 11/24 | 두 캐릭터가 이동·공격·가드하며 체력이 줄어든다. 전체 화면 전송 40FPS 이상, 로직 60틱/초 유지 |
| M2 · 격투게임다운 시스템 | 11/25 ~ 12/1 | 커맨드 필살기·카운터·라운드, CPU 대전, 화면 60FPS 안정 유지 |
| M3 · 아케이드 모드 완성과 최종 점검 | 12/2 ~ 12/8 | 타이틀부터 엔딩까지 오류 없이 진행, 최소 45FPS / 평균 60FPS |

```mermaid
gantt
    title PI FIGHTER 97 개발 일정
    dateFormat YYYY-MM-DD
    axisFormat %m/%d
    section 0 사전 검증
    0.1 개발 환경 구축 :done, 2026-11-17, 1d
    0.2 단계별 FPS 벤치마크 :done, 2026-11-17, 1d
    section 1 게임 엔진 / 최적화
    1.1 60Hz 고정 틱 루프 + 렌더 스킵 :2026-11-18, 3d
    1.2 디스플레이 출력 (64MHz numpy 전송) :2026-11-18, 2d
    1.3 입력 모듈 (조이스틱·A/B) :2026-11-20, 2d
    1.4 FPS 카운터 + 측정 로그 :2026-11-22, 2d
    1.5 부분 갱신 + RGB565 사전 변환 :2026-11-25, 3d
    1.6 60FPS 상한·틱 동기화·영역 합치기 :2026-11-28, 3d
    1.7 입력 지연(ms) 측정 :2026-12-04, 2d
    section 2 전투 시스템
    2.1 캐릭터 상태 머신 :2026-11-19, 3d
    2.2 히트박스 + 펀치/킥 + 가드 :2026-11-21, 4d
    2.3 프레임 데이터 :2026-11-25, 2d
    2.4 카운터·상쇄 판정 + 히트스톱 :2026-11-27, 3d
    2.5 입력 버퍼 + 커맨드 필살기 :2026-11-26, 4d
    2.6 투사체·필살 게이지·초필살기 :2026-11-29, 3d
    2.7 입력 재생 디버그 :2026-11-30, 2d
    section 3 게임 흐름 / UI
    3.1 체력 바·타이머·게이지 HUD :2026-11-22, 3d
    3.2 라운드 시스템 + 연출 :2026-11-28, 4d
    3.3 타이틀·캐릭터 선택·VS :2026-12-02, 3d
    3.4 아케이드 진행·컨티뉴·엔딩 :2026-12-04, 4d
    section 4 CPU AI
    4.1 규칙 기반 AI 1단계 :2026-11-27, 5d
    4.2 난이도 상승 + 보스 패턴 :2026-12-03, 4d
    section 5 리소스
    5.1 강철 스프라이트 + 배경 :2026-11-18, 7d
    5.2 유나 스프라이트 + 이펙트 :2026-11-25, 7d
    5.3 보스·로고·초상화·엔딩 :2026-12-02, 6d
    section 6 테스트 / 문서화
    6.1 1주차 실기 테스트 :2026-11-24, 1d
    6.1 2주차 실기 테스트 :2026-12-01, 1d
    6.1 3주차 실기 테스트 :2026-12-08, 1d
    6.2 장시간 플레이 테스트 :2026-12-06, 2d
    6.3 최적화 결과 정리 :2026-12-07, 2d
    section 마일스톤
    M1 기본 엔진과 대전 뼈대 :milestone, 2026-11-24, 0d
    M2 격투게임다운 시스템 :milestone, 2026-12-01, 0d
    M3 아케이드 모드 완성 :milestone, 2026-12-08, 0d
```

## 문서

- [프로젝트 제안서](docs/proposal.md)
- [FPS 벤치마크](bench/README.md)

## 엔진 검증

```bash
python3 -m unittest discover tests      # 하드웨어 없이 실행 가능
python3 tools/check_loop.py             # 고정 틱 루프 : 렌더 0~100ms에서 로직 60틱/초 유지 확인
python3 tools/check_display.py          # 디스플레이 : 전체 화면 전송 FPS, 합성/변환/전송 시간 (본넷 필요)
python3 tools/check_input.py            # 입력 : 화면에 누른 버튼·방향·횟수 표시 (A+B 2초 = 종료)
python3 tools/measure.py --stage <이름>  # 최적화 단계별 측정 : 프레임별 CSV + summary.csv 누적
python3 tools/play_state.py             # 상태 머신 : P1 조작 + P2 허수아비 (A+B 2초 = 종료)
```

`pifighter/engine/loop.py` 의 `FixedTickLoop` 은 판정 로직을 별도 스레드에서 60Hz 마감 시각에 맞춰 실행하고, 화면은 가장 최신 틱의 스냅샷만 그린다(렌더 스킵). Pi 5 실측(2026-11-23) : 실제 64MHz numpy 전체 화면 전송과 함께 돌렸을 때 화면 47.0FPS, 로직 60.00틱/초, 틱 지연 p99 0.12ms. 단일 스레드 누적 방식(`mode="accum"`)은 틱 수는 같지만 틱 지연 p99가 21.4ms로 한 틱보다 커서 기본값으로 쓰지 않는다. 가짜 렌더 측정 원본 : [`bench/results/loop_check_2026-11-23.csv`](bench/results/loop_check_2026-11-23.csv)

`pifighter/display.py` 의 `Display` 는 SPI 64MHz로 본넷을 열고 numpy로 만든 RGB565 바이트를 바로 전송한다(180도 회전은 numpy 뒤집기로 처리, `blit()` 으로 부분 전송 가능). `pifighter/render.py` 의 `FrameComposer` 는 배경 → 캐릭터 → 이펙트 → UI 순서로 한 장을 합성한다. Pi 5 실측(2026-11-23) : 전체 화면 45.3FPS (합성 0.55ms, 변환 1.13ms, 전송 20.2ms), 60Hz 루프 안에서 44.9FPS + 로직 60.0틱/초. 원본 : [`bench/results/display_check_2026-11-23.csv`](bench/results/display_check_2026-11-23.csv)

`pifighter/input.py` 의 `InputReader` 는 매 틱 조이스틱·A/B를 읽어 누른 순간(`pressed`)·누르는 중(`held`)·뗀 순간(`released`)을 나누고, 두 방향 동시 입력은 대각선(숫자패드 1~9), 좌+우·상+하는 중립으로 처리한다. `debounce_ticks` 로 떨림 필터 길이를 정한다(기본 1틱). Pi 5 실기 확인(2026-11-23) : 4방향·대각선 정상, A 빠른 연타 중 가장 짧은 입력도 3틱(약 50ms)이라 틱 샘플링으로 씹힘 없음, poll 0.07ms/틱. 조이스틱 가운데를 누르면 방향 접점도 같이 눌리는 경우가 있어 CENTER는 게임 조작에 쓰지 않는다.

`pifighter/metrics.py` 의 `FpsCounter` 는 화면 구석에 FPS를 표시하고(조이스틱 가운데 버튼으로 켜기/끄기), `FrameLogger` 는 프레임마다 합성·변환·전송 시간과 FPS를 모아 CSV로 저장한다. `tools/measure.py` 는 표준 테스트 장면(`pifighter/bench_scene.py`)을 같은 조건으로 돌려 `bench/results/frames/` 에 프레임별 기록, [`bench/results/summary.csv`](bench/results/summary.csv) 에 단계 요약을 남긴다. Pi 5 실측(2026-11-23, 10초) : numpy 전체 전송 64MHz 45.7FPS(최저 44.7), 24MHz 20.2FPS, 두 경우 모두 로직 60.00틱/초.

`pifighter/fighter.py` 의 `Fighter` 는 대기·이동·점프·앉기·공격·가드·피격·다운 중 한 상태만 가지며, 상태마다 받을 수 있는 입력이 정해져 있다(공격 중 이동 불가, 공중·경직 중 입력 무시 등). 공격은 발생·지속·후딜레이 틱 수를 `data/characters/*.json` 에서 읽는다. 뒤 방향을 누르고 있으면 상대가 공격할 때 가드, ↙ 는 앉아 가드이며, 조작은 항상 캐릭터가 보는 쪽 기준이라 좌우가 바뀌어도 같다. 테스트 도구는 조이스틱 가운데 버튼이 방향 접점과 같이 눌려 불안정하므로 A+B 2초 누르기로 종료한다.
