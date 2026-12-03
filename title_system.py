from collections import defaultdict
from datetime import timedelta
from uuid import uuid4

from draw_storage import DEFAULT_DB_PATH, open_database


METRIC_LABELS = {
    "total": "누적 완료 미션",
    "streak": "연속 완료일",
    "hard": "어려움 미션 완료",
    "monthly": "월간 완료 미션",
}

DEFAULT_TITLES_V1 = (
    ("completed-1", "첫걸음", "누적 미션 1회 완료", "total", 1),
    ("completed-10", "꾸준한 실천가", "누적 미션 10회 완료", "total", 10),
    ("completed-30", "미션 수집가", "누적 미션 30회 완료", "total", 30),
    ("completed-100", "미션 마스터", "누적 미션 100회 완료", "total", 100),
    ("streak-3", "삼일의 다짐", "3일 연속 미션 완료", "streak", 3),
    ("streak-7", "일주일의 약속", "7일 연속 미션 완료", "streak", 7),
    ("streak-30", "한 달의 도전", "30일 연속 미션 완료", "streak", 30),
    ("hard-1", "도전의 시작", "어려움 미션 1회 완료", "hard", 1),
    ("hard-10", "난이도 정복자", "어려움 미션 10회 완료", "hard", 10),
    ("hard-30", "강철 의지", "어려움 미션 30회 완료", "hard", 30),
    ("monthly-10", "월간 실천가", "한 달에 미션 10회 완료", "monthly", 10),
    ("monthly-20", "월간 개척자", "한 달에 미션 20회 완료", "monthly", 20),
    ("monthly-25", "월간 마스터", "한 달에 미션 25회 완료", "monthly", 25),
)

DEFAULT_TITLES_V2 = (
    ("completed-2", "두 번째 발걸음", "누적 미션 2회 완료", "total", 2),
    ("completed-5", "다섯 번의 약속", "누적 미션 5회 완료", "total", 5),
    ("completed-15", "성실의 씨앗", "누적 미션 15회 완료", "total", 15),
    ("completed-20", "꾸준함의 힘", "누적 미션 20회 완료", "total", 20),
    ("completed-50", "반백의 도전자", "누적 미션 50회 완료", "total", 50),
    ("completed-75", "일상 정복자", "누적 미션 75회 완료", "total", 75),
    ("completed-150", "습관 설계자", "누적 미션 150회 완료", "total", 150),
    ("completed-200", "미션의 달인", "누적 미션 200회 완료", "total", 200),
    ("completed-300", "도전의 기록자", "누적 미션 300회 완료", "total", 300),
    ("completed-500", "오백 번의 성취", "누적 미션 500회 완료", "total", 500),
    ("completed-700", "칠백 번의 열정", "누적 미션 700회 완료", "total", 700),
    ("completed-1000", "천 번의 기적", "누적 미션 1000회 완료", "total", 1000),
    ("streak-2", "이틀의 약속", "2일 연속 미션 완료", "streak", 2),
    ("streak-5", "작심오일", "5일 연속 미션 완료", "streak", 5),
    ("streak-10", "열흘의 리듬", "10일 연속 미션 완료", "streak", 10),
    ("streak-14", "2주 연속 도전자", "14일 연속 미션 완료", "streak", 14),
    ("streak-21", "습관의 궤도", "21일 연속 미션 완료", "streak", 21),
    ("streak-60", "두 달의 성실", "60일 연속 미션 완료", "streak", 60),
    ("streak-90", "석 달의 끈기", "90일 연속 미션 완료", "streak", 90),
    ("streak-100", "백일의 기적", "100일 연속 미션 완료", "streak", 100),
    ("streak-365", "365일의 전설", "365일 연속 미션 완료", "streak", 365),
    ("hard-2", "난관을 넘어서", "어려움 미션 2회 완료", "hard", 2),
    ("hard-3", "도전의 연속", "어려움 미션 3회 완료", "hard", 3),
    ("hard-5", "난관 돌파자", "어려움 미션 5회 완료", "hard", 5),
    ("hard-15", "고난의 정복자", "어려움 미션 15회 완료", "hard", 15),
    ("hard-20", "강철의 도전자", "어려움 미션 20회 완료", "hard", 20),
    ("hard-50", "극한의 달인", "어려움 미션 50회 완료", "hard", 50),
    ("hard-75", "불굴의 의지", "어려움 미션 75회 완료", "hard", 75),
    ("hard-100", "어려움 백전백승", "어려움 미션 100회 완료", "hard", 100),
    ("monthly-5", "월간 워밍업", "한 달에 미션 5회 완료", "monthly", 5),
    ("monthly-8", "월간 활동가", "한 달에 미션 8회 완료", "monthly", 8),
    ("monthly-12", "월간 열두 걸음", "한 달에 미션 12회 완료", "monthly", 12),
    ("monthly-15", "월간 정진가", "한 달에 미션 15회 완료", "monthly", 15),
    ("monthly-18", "월간 꾸준러", "한 달에 미션 18회 완료", "monthly", 18),
    ("monthly-24", "월간 집중가", "한 달에 미션 24회 완료", "monthly", 24),
    ("monthly-30", "월간 달인", "한 달에 미션 30회 완료", "monthly", 30),
    ("monthly-31", "매일 실천가", "한 달에 미션 31회 완료", "monthly", 31),
)

DEFAULT_TITLES = DEFAULT_TITLES_V1 + DEFAULT_TITLES_V2


def _ensure_title_tables(connection):
    connection.execute("""
        CREATE TABLE IF NOT EXISTS title_catalog (
            position INTEGER PRIMARY KEY,
            title_id TEXT UNIQUE NOT NULL,
            name TEXT NOT NULL,
            description TEXT NOT NULL,
            metric TEXT NOT NULL,
            threshold INTEGER NOT NULL CHECK (threshold > 0)
        )
    """)
    connection.execute("""
        CREATE TABLE IF NOT EXISTS title_catalog_meta (
            name TEXT PRIMARY KEY,
            value TEXT NOT NULL
        )
    """)
    for version, titles in (
        ("default-titles-v1", DEFAULT_TITLES_V1),
        ("default-titles-v2", DEFAULT_TITLES_V2),
    ):
        seeded = connection.execute(
            "SELECT 1 FROM title_catalog_meta WHERE name = ?", (version,)
        ).fetchone()
        if seeded is None:
            _insert_default_titles(connection, titles)
            connection.execute(
                "INSERT INTO title_catalog_meta (name, value) VALUES (?, '1')",
                (version,),
            )


def _insert_default_titles(connection, titles):
    existing_ids = {
        title_id for title_id, in connection.execute(
            "SELECT title_id FROM title_catalog"
        )
    }
    position = connection.execute(
        "SELECT COALESCE(MAX(position), 0) + 1 FROM title_catalog"
    ).fetchone()[0]
    for title in titles:
        title_id = title[0]
        if title_id in existing_ids:
            continue
        connection.execute(
            "INSERT INTO title_catalog "
            "(position, title_id, name, description, metric, threshold) "
            "VALUES (?, ?, ?, ?, ?, ?)",
            (position, *title),
        )
        existing_ids.add(title_id)
        position += 1


def _ensure_settings_table(connection):
    connection.execute("""
        CREATE TABLE IF NOT EXISTS title_settings (
            setting_key TEXT PRIMARY KEY,
            setting_value TEXT NOT NULL
        )
    """)


def list_title_definitions(db_path=DEFAULT_DB_PATH):
    with open_database(db_path) as connection:
        connection.execute("BEGIN IMMEDIATE")
        _ensure_title_tables(connection)
        rows = connection.execute(
            "SELECT title_id, name, description, metric, threshold, position "
            "FROM title_catalog ORDER BY position"
        ).fetchall()
    return [
        {
            "id": title_id,
            "name": name,
            "description": description,
            "metric": metric,
            "threshold": threshold,
            "position": position,
        }
        for title_id, name, description, metric, threshold, position in rows
    ]


def save_title(title_id, name, description, metric, threshold, db_path=DEFAULT_DB_PATH):
    name = " ".join(name.split())
    description = " ".join(description.split())
    if not 1 <= len(name) <= 40:
        raise ValueError("칭호 이름은 1~40자로 입력해 주세요.")
    if len(description) > 120:
        raise ValueError("칭호 설명은 120자 이내로 입력해 주세요.")
    if metric not in METRIC_LABELS:
        raise ValueError("칭호 획득 조건을 선택해 주세요.")
    if not isinstance(threshold, int) or isinstance(threshold, bool) or threshold < 1:
        raise ValueError("기준 횟수는 1 이상의 정수로 입력해 주세요.")
    if threshold > 100000:
        raise ValueError("기준 횟수는 100000 이하여야 합니다.")
    if metric == "monthly" and threshold > 31:
        raise ValueError("월간 기준 횟수는 31 이하여야 합니다.")

    with open_database(db_path) as connection:
        connection.execute("BEGIN IMMEDIATE")
        _ensure_title_tables(connection)
        existing_names = connection.execute(
            "SELECT name FROM title_catalog WHERE title_id != ?", (title_id,)
        ).fetchall()
        if any(existing_name.casefold() == name.casefold() for existing_name, in existing_names):
            raise ValueError("같은 이름의 칭호가 이미 있습니다.")

        if title_id:
            updated = connection.execute(
                "UPDATE title_catalog SET name = ?, description = ?, metric = ?, threshold = ? "
                "WHERE title_id = ?",
                (name, description, metric, threshold, title_id),
            )
            if updated.rowcount == 0:
                raise ValueError("이미 삭제된 칭호입니다.")
        else:
            position = connection.execute(
                "SELECT COALESCE(MAX(position), 0) + 1 FROM title_catalog"
            ).fetchone()[0]
            title_id = f"title-{uuid4().hex}"
            connection.execute(
                "INSERT INTO title_catalog (position, title_id, name, description, metric, threshold) "
                "VALUES (?, ?, ?, ?, ?, ?)",
                (position, title_id, name, description, metric, threshold),
            )
    return title_id


def delete_title(title_id, db_path=DEFAULT_DB_PATH):
    if not title_id:
        raise ValueError("삭제할 칭호를 선택해 주세요.")
    with open_database(db_path) as connection:
        connection.execute("BEGIN IMMEDIATE")
        _ensure_title_tables(connection)
        deleted = connection.execute(
            "DELETE FROM title_catalog WHERE title_id = ?", (title_id,)
        )
        if deleted.rowcount == 0:
            raise ValueError("이미 삭제된 칭호입니다.")
        _ensure_settings_table(connection)
        connection.execute(
            "DELETE FROM title_settings WHERE setting_key = 'selected_title' "
            "AND setting_value = ?",
            (title_id,),
        )


def earned_titles(records, definitions=None):
    if definitions is None:
        definitions = [
            {
                "id": title_id,
                "name": name,
                "description": description,
                "metric": metric,
                "threshold": threshold,
                "position": index,
            }
            for index, (title_id, name, description, metric, threshold)
            in enumerate(DEFAULT_TITLES, start=1)
        ]
    completed = sorted(
        (record for record in records if record.completed),
        key=lambda record: record.draw.date,
    )
    earned_dates = {}

    def earn(title_id, earned_on):
        previous = earned_dates.get(title_id)
        if previous is None or earned_on < previous:
            earned_dates[title_id] = earned_on

    for metric, relevant_records in (
        ("total", completed),
        ("hard", [
            record for record in completed
            if record.draw.mission.difficulty == "어려움"
        ]),
    ):
        for title in definitions:
            threshold = title["threshold"]
            if title["metric"] == metric and len(relevant_records) >= threshold:
                earn(title["id"], relevant_records[threshold - 1].draw.date)

    streak = 0
    previous_day = None
    for record in completed:
        day = record.draw.date
        streak = streak + 1 if previous_day and day == previous_day + timedelta(days=1) else 1
        previous_day = day
        for title in definitions:
            if title["metric"] == "streak" and streak >= title["threshold"]:
                earn(title["id"], day - timedelta(days=streak - title["threshold"]))

    monthly_records = defaultdict(list)
    for record in completed:
        monthly_records[(record.draw.date.year, record.draw.date.month)].append(record)
    for records_in_month in monthly_records.values():
        for title in definitions:
            threshold = title["threshold"]
            if title["metric"] == "monthly" and len(records_in_month) >= threshold:
                earn(title["id"], records_in_month[threshold - 1].draw.date)

    definitions_by_id = {title["id"]: title for title in definitions}
    milestone_order = {
        title["id"]: title.get("position", index)
        for index, title in enumerate(definitions)
    }
    return [
        {
            "id": title_id,
            "name": definitions_by_id[title_id]["name"],
            "description": definitions_by_id[title_id]["description"],
            "earnedOn": earned_on.isoformat(),
        }
        for title_id, earned_on in sorted(
            earned_dates.items(),
            key=lambda item: (item[1], milestone_order[item[0]]),
        )
    ]


def load_selected_title(db_path=DEFAULT_DB_PATH):
    with open_database(db_path) as connection:
        _ensure_settings_table(connection)
        row = connection.execute(
            "SELECT setting_value FROM title_settings WHERE setting_key = 'selected_title'"
        ).fetchone()
    return row[0] if row else ""


def save_selected_title(title_id, db_path=DEFAULT_DB_PATH):
    with open_database(db_path) as connection:
        _ensure_settings_table(connection)
        if title_id:
            connection.execute(
                "INSERT OR REPLACE INTO title_settings (setting_key, setting_value) "
                "VALUES ('selected_title', ?)",
                (title_id,),
            )
        else:
            connection.execute(
                "DELETE FROM title_settings WHERE setting_key = 'selected_title'"
            )
