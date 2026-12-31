# Terran SC2 Bot (Pure `burnysc2` / MIT)

`C:\work\sc2-bot-home` 기준 **순수 `burnysc2` (MIT)** 기반 Terran 봇 프로젝트입니다.  
GPL-3.0 의존성(`map-analyzer` / `SC2MapAnalysis`, `cython-extensions-sc2`)과 `ares-sc2`를 제거해 MIT/BSD 계열 패키지만 사용합니다.

## 현재 전략: 리퍼 패스트 확장(1-1-1) → MMM+Tank

- **오프닝 (`bot/build_order.py`)**
  - `14` 서플라이 디포 → `16` 병영 → `16` 정제소 → `19` 궤도사령부 + 리퍼 → `20` 앞마당 사령부 → `21` 서플라이 디포 → `24` 군수공장 + 가스2 → 우주공항
  - 중반 확장: 병영 `3→5`개(첫 반응로, 다음 2개 기술실, 이후 반응로), 군수공장 기술실(공성 전차, 가스 누적 시 2군수공장), 우주공항 반응로(의료선), 공학연구소(+1/+1 → 무기고 +2/+2), 제3 확장, 자동 지게로봇, 서플라이 디포 자동 개폐
  - 애드온 건물 배치 시 우측 `2×2` 애드온 공간을 함께 확인해 막힘을 방지
  - 공격받는 중에는 3멀티·2군수공장·추가 가스를 일시 보류해 방어에 집중
- **전투/공격 로직 (`bot/combat.py`)**
  - **리퍼 초반 정찰/견제**: `KD8CHARGE` 수류탄 + 카이팅 + 체력 55% 미만 후퇴
  - **방어 우선**: 본진/멀티 반경 24 이내 적 진입 시 즉시 방어
  - **공격 타이밍**: 자극제 완료 후 병력 인구수 `≥ 20` & 공성 전차 `≥ 1`, 또는 병력 인구수 `≥ 36`, 또는 `7:00` 이후 병력 인구수 `≥ 20` 시 공격 전환 (`< 10` 시 재집결)
  - **병종별 마이크로**: 해병/불곰 자동 자극제 및 카이팅, 공성 전차 공성/해제(지상 적 필터링), 의료선 치료 및 본대 추종

## 실행 방법

```cmd
:: 가상환경 의존성 설치
C:\work\sc2-bot-home\.venv\Scripts\python.exe -m pip install -r C:\work\sc2-bot-home\requirements.txt

:: 기본 실행
C:\work\sc2-bot-home\.venv\Scripts\python.exe C:\work\sc2-bot-home\run.py

:: 실시간 + 난이도/종족 지정
C:\work\sc2-bot-home\.venv\Scripts\python.exe C:\work\sc2-bot-home\run.py --map C:\sc2project\map\Simple64.SC2Map --enemy-race Zerg --difficulty Hard --realtime
```

## 제출 패키징 제외 기준

제출 압축 시 아래 항목은 **제외**합니다.

- `.venv/`
- `external/`
- `__pycache__/`, `*.pyc`, `*.SC2Replay`, `*.log`, `replays/`, `data/`

제출 포함 대상:

- `bot/` (`__init__.py`, `main.py`, `build_order.py`, `combat.py`)
- `config.yml`
- `run.py`
- `requirements.txt`
- `README.md`
