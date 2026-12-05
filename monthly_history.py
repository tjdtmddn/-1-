from datetime import date


def group_records_by_month(records):
    grouped = {}
    for day_key, record in records.items():
        day = date.fromisoformat(day_key)
        grouped.setdefault((day.year, day.month), {})[day_key] = record
    return dict(sorted(grouped.items(), reverse=True))
