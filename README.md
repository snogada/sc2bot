# Terran SC2 Bot (`ares-sc2`)

`C:\work\sc2-bot-home` 기준 `ares-sc2 2.36.0` 기반 Terran 봇 프로젝트입니다.

## 현재 전략: 리퍼 패스트 확장(1-1-1) → MMM+Tank

- **오프닝 (`bot/build_order.py`)**
  - `14` 서플라이 디포 → `16` 병영 → `16` 정제소 → `19` 궤도사령부 + 리퍼 → `20` 앞마당 사령부 → `21` 서플라이 디포 → 반응로 → `24` 군수공장 + 가스2 → 우주공항
  - 중반 확장: 병영 `3→5`개(반응로/기술실 배분), 군수공장 기술실(공성 전차), 우주공항 반응로(의료선), 공학연구소(+1/+1 → 무기고 +2/+2), 제3 확장, 자동 지게로봇, 서플라이 디포 자동 개폐
- **전투/공격 로직 (`bot/combat.py`)**
  - **리퍼 초반 정찰/견제**: `ReaperGrenade` + `StutterUnitBack` + 저체력 후퇴
  - **방어 우선**: 본진/멀티 반경 24 이내 적 진입 시 즉시 방어
  - **공격 타이밍**: 자극제 완료 후 병력 인구수 `>= 16`, 또는 병력 인구수 `>= 28`, 또는 5분 30초 이후 병력 인구수 `>= 12` 시 공격 전환 (`< 8` 시 재집결)
  - **병종별 마이크로**: 해병/불곰 자동 자극제 및 카이팅, 공성 전차 `SiegeTankDecision`(지상 적 필터링), 의료선 `MedivacHeal` + 본대 추종

## 환경 복구 내역

- `.venv` (Python 3.10.8, Windows x64)
  - `burnysc2 7.3.0` → **`burnysc2 6.5.0`** 다운그레이드 (`ares-sc2 2.36.0` 및 `cython-extensions-sc2 0.4.6` 호환)
  - `pys2clientprotocol` 제거 후 `s2clientprotocol==5.0.17.98745.0` 재설치
  - `cython-extensions-sc2==0.4.6` (prebuilt `cp310-win_amd64` wheel) 설치
  - `map-analyzer==0.2.0` (`raspersc2/SC2MapAnalysis@6dec297`) 설치
  - `tqdm`, `scikit-learn` 설치
  - `.venv\Lib\site-packages\ares_sc2.pth`에 `external\ares-sc2` 루트 경로 추가 (`sc2_helper` 임포트 지원)

## 실행 방법

```cmd
:: 기본 실행 (Simple64, Terran vs Random Easy, fastest)
C:\work\sc2-bot-home\.venv\Scripts\python.exe C:\work\sc2-bot-home\run.py

:: 실시간 + 난이도/종족 지정
C:\work\sc2-bot-home\.venv\Scripts\python.exe C:\work\sc2-bot-home\run.py --enemy-race Zerg --difficulty Medium --realtime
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
