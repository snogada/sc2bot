"""Local runner for TerranBot against AI or another TerranBot."""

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
    Path(r"C:\work\sc2-bot-home\maps\Simple128.SC2Map"),
    Path(r"C:\sc2project\map\Simple128.SC2Map"),
)


def resolve_map(map_arg: str) -> Any:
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

    if map_arg.lower() == "simple128":
        for fallback in DEFAULT_MAP_FALLBACKS:
            if fallback.is_file():
                return maps.Map(fallback)

    raise FileNotFoundError(
        f"Map '{map_arg}' not found."
    )


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Run TerranBot locally."
    )

    parser.add_argument(
        "--map",
        default="simple128",
    )

    parser.add_argument(
        "--race",
        default="Terran",
        choices=[r.name for r in Race],
        help="Bot race (Terran, Zerg, Protoss, Random).",
    )

    parser.add_argument(
        "--enemy-race",
        default="Random",
        choices=[r.name for r in Race],
    )

    parser.add_argument(
        "--difficulty",
        default="Easy",
        choices=[d.name for d in Difficulty],
    )

    parser.add_argument(
        "--realtime",
        action="store_true",
    )

    parser.add_argument(
        "--save-replay",
        default=None,
    )

    # NEW: Bot vs Bot mode
    parser.add_argument(
        "--bot-vs-bot",
        action="store_true",
        help="Run TerranBot vs TerranBot.",
    )

    return parser.parse_args()


def main() -> None:
    args = parse_args()

    game_map = resolve_map(args.map)

    bot_race = Race[args.race]

    if args.bot_vs_bot:
        print(f"Starting MultiRaceBot ({bot_race.name}) vs MultiRaceBot ({Race[args.enemy_race].name})")

        players = [
            Bot(bot_race, TerranBot()),
            Bot(Race[args.enemy_race], TerranBot()),
        ]

    else:
        enemy_race = Race[args.enemy_race]
        difficulty = Difficulty[args.difficulty]
        print(f"Starting MultiRaceBot ({bot_race.name}) vs Computer ({enemy_race.name} {difficulty.name})")

        players = [
            Bot(bot_race, TerranBot()),
            Computer(enemy_race, difficulty),
        ]

    result = run_game(
        game_map,
        players,
        realtime=args.realtime,
        save_replay_as=args.save_replay,
    )

    print(f"Game finished: {result}")

    if args.save_replay:
        replay_path = Path(args.save_replay)

        if replay_path.is_file():
            print(f"Replay saved: {replay_path}")
            print(f"Replay size: {replay_path.stat().st_size} bytes")
        else:
            print("ERROR: Replay file was not created!")
            print(f"Expected path: {replay_path}")


if __name__ == "__main__":
    main()