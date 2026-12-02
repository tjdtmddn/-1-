from datetime import date


def group_records_by_month(records):
    grouped = {}
    for day_key, record in records.items():
        day = date.fromisoformat(day_key)
        grouped.setdefault((day.year, day.month), {})[day_key] = record
    return dict(sorted(grouped.items(), reverse=True))


def group_records_by_year(records):
    grouped = {}
    for (year, month), month_records in group_records_by_month(records).items():
        grouped.setdefault(year, {})[month] = {
            "completed": sum(record["completed"] for record in month_records.values()),
            "total": len(month_records),
        }
    return dict(sorted(grouped.items(), reverse=True))
