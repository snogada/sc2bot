"""Local runner for TerranBot against the StarCraft II built-in AI."""

from __future__ import annotations

import argparse
from pathlib import Path
from typing import Any

from sc2 import maps
from sc2.data import Difficulty, Race
from sc2.main import run_game
from sc2.paths import Paths
from sc2.player import Bot, Computer

from bot import TerranBot

DEFAULT_MAP_FALLBACKS = (
    Path(r"C:\work\sc2-bot-home\maps\Simple64.SC2Map"),
    Path(r"C:\sc2project\map\Simple64.SC2Map"),
)


def resolve_map(map_arg: str) -> Any:
    """Resolve map from SC2 Maps folder, an explicit file path, or local fallbacks."""
    candidate = Path(map_arg)
    if candidate.is_file():
        return maps.Map(candidate)

    try:
        return maps.get(map_arg)
    except Exception:
        pass

    sc2_map_file = Paths.MAPS / f"{map_arg}.SC2Map"
    if sc2_map_file.is_file():
        return maps.Map(sc2_map_file)

    if map_arg.lower() == "simple64":
        for fallback in DEFAULT_MAP_FALLBACKS:
            if fallback.is_file():
                return maps.Map(fallback)

    raise FileNotFoundError(
        f"Map '{map_arg}' not found in '{Paths.MAPS}' or fallback locations. "
        "Pass an explicit path to a .SC2Map file via --map."
    )


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Run TerranBot locally.")
    parser.add_argument(
        "--map",
        default="Simple64",
        help="Map name in SC2 Maps directory or path to a .SC2Map file.",
    )
    parser.add_argument(
        "--enemy-race",
        default="Random",
        choices=[r.name for r in Race],
        help="Built-in AI race.",
    )
    parser.add_argument(
        "--difficulty",
        default="Easy",
        choices=[d.name for d in Difficulty],
        help="Built-in AI difficulty.",
    )
    parser.add_argument(
        "--realtime",
        action="store_true",
        help="Run in realtime mode instead of fastest possible.",
    )
    parser.add_argument(
        "--save-replay",
        default=None,
        help="Optional path to save replay (.SC2Replay).",
    )
    return parser.parse_args()


def main() -> None:
    args = parse_args()
    game_map = resolve_map(args.map)
    enemy_race = Race[args.enemy_race]
    difficulty = Difficulty[args.difficulty]

    result = run_game(
        game_map,
        [
            Bot(Race.Terran, TerranBot()),
            Computer(enemy_race, difficulty),
        ],
        realtime=args.realtime,
        save_replay_as=args.save_replay,
    )
    print(f"Game finished: {result}")


if __name__ == "__main__":
    main()
