import tkinter as tk
from datetime import date
from tkinter import ttk


def group_records_by_month(records):
    grouped = {}
    for day_key, record in records.items():
        day = date.fromisoformat(day_key)
        grouped.setdefault((day.year, day.month), {})[day_key] = record
    return dict(sorted(grouped.items(), reverse=True))


class MonthlyMissionHistory(ttk.Frame):
    def __init__(self, parent, title, records=None):
        super().__init__(parent, padding=12)
        self.records = {}
        self.month_records = {}
        self.months = []
        self.current_month = None
        self.visible_days = []

        self._build(title)
        self.refresh(records or {})

    def _build(self, title):
        ttk.Label(self, text=title, font=("맑은 고딕", 18, "bold")).pack(
            anchor="w", pady=(0, 12)
        )

        header = ttk.Frame(self)
        header.pack(fill="x", pady=(0, 8))
        self.previous_button = ttk.Button(
            header, text="◀", width=4, command=self._previous_month
        )
        self.previous_button.pack(side="left")
        self.month_label = ttk.Label(
            header, font=("맑은 고딕", 13, "bold"), anchor="center"
        )
        self.month_label.pack(side="left", fill="x", expand=True)
        self.next_button = ttk.Button(
            header, text="▶", width=4, command=self._next_month
        )
        self.next_button.pack(side="right")
        self.summary_label = ttk.Label(self, anchor="e")
        self.summary_label.pack(fill="x", pady=(0, 8))

        content = ttk.Frame(self)
        content.pack(fill="both", expand=True)
        date_frame = ttk.LabelFrame(content, text="날짜별 기록", padding=8)
        date_frame.pack(side="left", fill="y")
        list_content = ttk.Frame(date_frame)
        list_content.pack(fill="both", expand=True)
        self.date_list = tk.Listbox(
            list_content, width=25, height=18, exportselection=False
        )
        self.date_list.pack(side="left", fill="both", expand=True)
        scrollbar = ttk.Scrollbar(
            list_content, orient="vertical", command=self.date_list.yview
        )
        scrollbar.pack(side="right", fill="y")
        self.date_list.configure(yscrollcommand=scrollbar.set)
        self.date_list.bind("<<ListboxSelect>>", self._select_date)

        detail = ttk.LabelFrame(content, text="선택한 기록", padding=(18, 14))
        detail.pack(side="left", fill="both", expand=True, padx=(16, 0))
        self.date_label = ttk.Label(
            detail, text="날짜를 선택해 주세요.", font=("맑은 고딕", 12, "bold")
        )
        self.date_label.pack(anchor="w", pady=(0, 14))
        self.mission_label = ttk.Label(
            detail, text="", font=("맑은 고딕", 16, "bold"), wraplength=430
        )
        self.mission_label.pack(anchor="w", pady=(0, 14))
        self.status_label = ttk.Label(detail, text="")
        self.status_label.pack(anchor="w")

    def refresh(self, records, selected_day=None):
        self.records = dict(records)
        self.month_records = group_records_by_month(self.records)
        self.months = list(self.month_records)

        if selected_day is not None:
            selected_month = (selected_day.year, selected_day.month)
            if selected_month not in self.months:
                self.months.append(selected_month)
                self.months.sort(reverse=True)
            self.current_month = selected_month
        elif self.current_month not in self.months:
            self.current_month = self.months[0] if self.months else (
                date.today().year,
                date.today().month,
            )
            if self.current_month not in self.months:
                self.months.append(self.current_month)
                self.months.sort(reverse=True)

        self._render_month(selected_day)

    def select_day(self, day):
        selected_month = (day.year, day.month)
        if selected_month not in self.months:
            self.months.append(selected_month)
            self.months.sort(reverse=True)
        self.current_month = selected_month
        self._render_month(day)

    def _render_month(self, selected_day=None):
        year, month = self.current_month
        self.month_label.configure(text=f"{year}년 {month}월")
        month_records = self.month_records.get((year, month), {})
        self.visible_days = sorted(
            (date.fromisoformat(day_key) for day_key in month_records),
            reverse=True,
        )
        completed_count = sum(
            1 for record in month_records.values() if record["completed"]
        )
        self.summary_label.configure(
            text=f"완료 {completed_count} / 전체 {len(month_records)}"
        )
        month_index = self.months.index(self.current_month)
        self.previous_button.configure(
            state="normal" if month_index < len(self.months) - 1 else "disabled"
        )
        self.next_button.configure(
            state="normal" if month_index > 0 else "disabled"
        )

        self.date_list.delete(0, tk.END)
        for day in self.visible_days:
            record = month_records[day.isoformat()]
            status = "완료" if record["completed"] else "진행 중"
            self.date_list.insert(tk.END, f"{day.isoformat()}  {status}")

        if selected_day is None and self.visible_days:
            selected_day = self.visible_days[0]
        if selected_day is not None:
            day_key = selected_day.isoformat()
            if selected_day in self.visible_days:
                index = self.visible_days.index(selected_day)
                self.date_list.selection_set(index)
                self.date_list.activate(index)
                self.date_list.see(index)
            self._show_record(selected_day, self.records.get(day_key))
        elif not self.visible_days:
            self._show_record(None, None)

    def _select_date(self, _event):
        selection = self.date_list.curselection()
        if not selection:
            return
        day = self.visible_days[selection[0]]
        record = self.records[day.isoformat()]
        self._show_record(day, record)

    def _show_record(self, day, record):
        if day is None:
            self.date_label.configure(text="이 달에는 저장된 미션 기록이 없습니다.")
            self.mission_label.configure(text="")
            self.status_label.configure(text="")
            return

        self.date_label.configure(text=day.isoformat())
        if record is None:
            self.mission_label.configure(
                text="이 날짜에는 저장된 미션이 없습니다.", foreground="#666666"
            )
            self.status_label.configure(text="미션 기록 없음")
            return

        self.mission_label.configure(
            text=record["mission"], foreground="#B52F2F"
        )
        status = "미션완료" if record["completed"] else "진행 중"
        self.status_label.configure(text=f"상태: {status}")

    def _previous_month(self):
        index = self.months.index(self.current_month)
        if index < len(self.months) - 1:
            self.current_month = self.months[index + 1]
            self._render_month()

    def _next_month(self):
        index = self.months.index(self.current_month)
        if index > 0:
            self.current_month = self.months[index - 1]
            self._render_month()
