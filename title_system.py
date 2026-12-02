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

DEFAULT_TITLES = (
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
    seeded = connection.execute(
        "SELECT 1 FROM title_catalog_meta WHERE name = 'default-titles-v1'"
    ).fetchone()
    if seeded is None:
        connection.executemany(
            "INSERT INTO title_catalog (title_id, name, description, metric, threshold) "
            "VALUES (?, ?, ?, ?, ?)",
            DEFAULT_TITLES,
        )
        connection.execute(
            "INSERT INTO title_catalog_meta (name, value) VALUES ('default-titles-v1', '1')"
        )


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
