import sqlite3
import sys
from datetime import date

from draw import draw_mission
from draw_storage import DailyDraw, load_draw, save_draw
from mission_catalog import active_missions
from mission_history import HistoryFormatError
from missions import DIFFICULTIES, MISSION_TYPE_LABELS, MISSION_TYPES


def choose_mission_type(available=MISSION_TYPES) -> str:
    options = {
        str(number): mission_type
        for number, mission_type in enumerate(MISSION_TYPES, 1)
        if mission_type in available
    }
    print("미션 종류를 선택하세요.")
    for number, mission_type in options.items():
        print(f"{number}. {MISSION_TYPE_LABELS[mission_type]}")

    while True:
        choice = input("번호 입력: ").strip()
        mission_type = options.get(choice)
        if mission_type is not None:
            return mission_type
        print("잘못된 입력입니다. 메뉴에 있는 번호를 입력해 주세요.")


def choose_difficulty(available=DIFFICULTIES) -> str:
    options = {
        str(number): difficulty
        for number, difficulty in enumerate(DIFFICULTIES, 1)
        if difficulty in available
    }
    print("난이도를 선택하세요.")
    for number, difficulty in options.items():
        print(f"{number}. {difficulty}")

    while True:
        choice = input("번호 입력: ").strip()
        difficulty = options.get(choice)
        if difficulty is not None:
            return difficulty
        print("잘못된 입력입니다. 메뉴에 있는 번호를 입력해 주세요.")


def main() -> int:
    today = date.today()
    try:
        results = {
            mission_type: load_draw(today, mission_type=mission_type)
            for mission_type in MISSION_TYPES
        }
        missing_types = [
            mission_type for mission_type in MISSION_TYPES
            if results[mission_type] is None
        ]
        missions_by_type = {
            mission_type: active_missions(mission_type=mission_type)
            for mission_type in missing_types
        }
        available_types = [
            mission_type for mission_type, missions in missions_by_type.items()
            if missions
        ]
        if available_types:
            mission_type = choose_mission_type(available_types)
            missions = missions_by_type[mission_type]
            difficulty = choose_difficulty({mission.difficulty for mission in missions})
            mission = draw_mission(missions, difficulty)
            results[mission_type] = save_draw(DailyDraw(today, mission, mission_type))
        elif not any(results.values()):
            print("추첨할 수 있는 활성 미션이 없습니다. 미션관리에서 미션을 추가하거나 활성화해 주세요.")
            return 1
    except (EOFError, KeyboardInterrupt):
        print("\n미션 선택을 취소했습니다.")
        return 1
    except (sqlite3.Error, OSError, HistoryFormatError) as error:
        print(f"추첨 결과 저장소를 사용할 수 없습니다. ({error})", file=sys.stderr)
        return 1

    for result in results.values():
        if result is None:
            continue
        print(f"\n오늘의 {MISSION_TYPE_LABELS[result.mission_type]} 미션")
        print(f"날짜: {result.date.isoformat()}")
        if result.mission.difficulty:
            print(f"난이도: {result.mission.difficulty}")
        print(f"미션: {result.mission.content}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
