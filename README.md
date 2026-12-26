# Terran SC2 Bot (`ares-sc2`)

`C:\work\sc2-bot-home` 기준 `ares-sc2 2.36.0` 기반 Terran 기본 봇 프로젝트입니다.

## 환경 복구 내역

- `.venv` (Python 3.10.8, Windows x64)
  - `burnysc2 7.3.0` → **`burnysc2 6.5.0`** 다운그레이드 (`ares-sc2 2.36.0` 및 `cython-extensions-sc2 0.4.6` 호환)
  - `pys2clientprotocol` 제거 후 `s2clientprotocol==5.0.17.98745.0` 재설치
  - `cython-extensions-sc2==0.4.6` (prebuilt `cp310-win_amd64` wheel) 설치
  - `map-analyzer==0.2.0` (`raspersc2/SC2MapAnalysis@6dec297`) 설치
  - `tqdm`, `scikit-learn` 설치
  - `.venv\Lib\site-packages\ares_sc2.pth`에 `external\ares-sc2` 루트 경로 추가 (`sc2_helper` 임포트 지원)
- 기존 `external\SC2MapAnalysis` (`eladyaniv01/SC2MapAnalysis`)는 `ares-sc2 2.36.0`이 요구하는 `map_analyzer` 패키지와 다르므로 사용하지 않으며, 설치된 `map-analyzer 0.2.0` wheel이 우선 로드됩니다.

> 참고: `pip check`에서 `map-analyzer 0.2.0 has requirement numpy<3.0.0,>=2.0.0, but you have numpy 1.26.4.` 경고가 표시될 수 있습니다(PyPI `burnysc2 6.5.0`이 `numpy<2.0.0`을 요구하기 때문). `ext_astar`, `cy_distance_to`, `CombatSimulator` 런타임 동작은 확인되었습니다.

## 실행 방법

```powershell
# 기본 실행 (Simple64, Terran vs Random Easy, fastest)
C:\work\sc2-bot-home\.venv\Scripts\python.exe C:\work\sc2-bot-home\run.py

# 맵/난이도/실시간 옵션 지정
C:\work\sc2-bot-home\.venv\Scripts\python.exe C:\work\sc2-bot-home\run.py `
  --map C:\sc2project\map\Simple64.SC2Map `
  --enemy-race Zerg `
  --difficulty Medium `
  --realtime
```

> `C:\Program Files (x86)\StarCraft II\Maps` 폴더가 없는 환경에서도 `C:\sc2project\map\Simple64.SC2Map` 경로를 자동으로 찾아 실행합니다.

## 제출 패키징 제외 기준

제출 압축 시 아래 항목은 **제외**합니다.

- `.venv/`
- `external/`
- `__pycache__/`, `*.pyc`, `*.SC2Replay`, `*.log`, `replays/`, `data/`

제출 포함 대상:

- `bot/` (`__init__.py`, `main.py`)
- `config.yml`
- `run.py`
- `requirements.txt`
- `README.md`
