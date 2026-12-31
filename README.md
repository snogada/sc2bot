# Multi-Race SC2 Bot (Pure `burnysc2` / MIT)

`C:\work\sc2-bot-home` 기준 **순수 `burnysc2` (MIT)** 기반 멀티 종족(Terran / Zerg / Protoss / Random) SC2 봇입니다.  
GPL-3.0 의존성(`map-analyzer` / `SC2MapAnalysis`, `cython-extensions-sc2`)과 `ares-sc2` 없이 MIT/BSD 계열 패키지만 사용합니다.

`Race.Random`으로 시작해도 `on_start()`에서 확정된 `self.race`에 맞춰 아래 빌드와 전투 로직이 자동 선택됩니다. (`TerranBot` / `MultiRaceBot` 동일 클래스)

## 종족별 전략

- **Terran (`bot/build_order.py`, `bot/combat.py`)** — **RFE(1-1-1) → MMM+Tank**
  - `14` 디포 → `16` 병영 → `16` 가스 → `19` 궤도사령부 + 리퍼 → `20` 앞마당 → `21` 디포 → `24` 군수공장 + 가스2 → 우주공항
  - 해병·불곰·의료선·공성 전차, 애드온 자동 배분, 자극제 우선 업글, 지게로봇, 디포 자동 개폐
- **Zerg (`bot/zerg_build_order.py`, `bot/zerg_combat.py`)** — **선 부화장(16/18/17) → 바퀴·궤멸충·히드라**
  - `13` 대군주 → `16` 앞마당 부화장 → `18` 추출장 → `17` 산란못 → 여왕 + 저글링 4기 → 바퀴소굴 → 번식지 → 히드라굴 + 진화장(+1/+1 → +2/+2)
  - 자동 펌핑(`EFFECT_INJECTLARVA`), 궤멸충 변태 및 부식성 담즙(`EFFECT_CORROSIVEBILE`), 카이팅
- **Protoss (`bot/protoss_build_order.py`, `bot/protoss_combat.py`)** — **관문 더블(14/16/17/20/20) → 광전사·불멸자·추적자(CIA)**
  - `14` 수정탑 → `16` 관문 → `17` 융화소 → `20` 앞마당 연결체 → `20` 인공제어소 → `21` 융화소2 → `22` 수정탑 → 로봇공학시설(불멸자·관측선) + 황혼의회(돌진·점멸) + 제련소(+1/+1 → +2/+2)
  - 자동 시간 증폭(`EFFECT_CHRONOBOOSTENERGYCOST`), 차원 관문 연구 및 소환(`warp_in`), 추적자 점멸·카이팅

## 테스트 방법

```cmd
:: 테란 / 저그 / 프로토스 / 랜덤 vs 내장 AI
C:\work\sc2-bot-home\.venv\Scripts\python.exe C:\work\sc2-bot-home\run.py --race Terran --enemy-race Protoss --difficulty Hard --realtime
C:\work\sc2-bot-home\.venv\Scripts\python.exe C:\work\sc2-bot-home\run.py --race Zerg --enemy-race Terran --difficulty Hard --realtime
C:\work\sc2-bot-home\.venv\Scripts\python.exe C:\work\sc2-bot-home\run.py --race Protoss --enemy-race Zerg --difficulty Hard --realtime
C:\work\sc2-bot-home\.venv\Scripts\python.exe C:\work\sc2-bot-home\run.py --race Random --enemy-race Random --difficulty Hard --realtime

:: 봇 vs 봇 (빠른 확인은 --realtime 제외)
C:\work\sc2-bot-home\.venv\Scripts\python.exe C:\work\sc2-bot-home\run.py --bot-vs-bot --race Zerg --enemy-race Protoss
```

## 제출 패키징 제외 기준

- **제외**: `.venv/`, `external/`, `__pycache__/`, `*.pyc`, `*.SC2Replay`, `*.log`, `replays/`, `data/`
- **포함**: `bot/`, `config.yml`, `run.py`, `requirements.txt`, `README.md`
