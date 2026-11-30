import json
import random
import secrets
import tkinter as tk
import uuid
from datetime import date
from pathlib import Path
from tkinter import messagebox, ttk

from monthly_history import MonthlyMissionHistory


class TeamMissionStore:
    def __init__(self, path: Path, missions):
        self.path = Path(path)
        self.missions = tuple(missions)
        if not self.missions:
            raise ValueError("미션 목록이 비어 있습니다.")

        if self.path.exists():
            with self.path.open("r", encoding="utf-8") as file:
                data = json.load(file)
            if not isinstance(data, dict):
                raise ValueError("팀 기록 파일의 형식이 올바르지 않습니다.")
            self.teams = data.get("teams")
            self.records = data.get("records")
            migrated = self._validate_data()
            if migrated:
                self._save()
        else:
            self.teams = {}
            self.records = {}

    def _validate_data(self):
        if not isinstance(self.teams, dict) or not isinstance(self.records, dict):
            raise ValueError("팀 기록 파일의 형식이 올바르지 않습니다.")

        migrated = False
        for team_id, team in self.teams.items():
            if (
                not isinstance(team_id, str)
                or not isinstance(team, dict)
                or not isinstance(team.get("name"), str)
                or not team["name"].strip()
            ):
                raise ValueError("팀 기록 파일에 올바르지 않은 팀 정보가 있습니다.")

            if "invite_code" not in team or "member_count" not in team:
                old_members = team.get("members")
                if (
                    not isinstance(old_members, list)
                    or len(old_members) < 2
                    or any(
                        not isinstance(member, str) or not member.strip()
                        for member in old_members
                    )
                ):
                    raise ValueError("팀 기록 파일에 올바르지 않은 팀 정보가 있습니다.")
                team["member_count"] = len(old_members)
                team["invite_code"] = self._new_invite_code()
                del team["members"]
                migrated = True

            if isinstance(team.get("invite_code"), str):
                team["invite_code"] = team["invite_code"].strip().upper()
            if (
                not isinstance(team.get("invite_code"), str)
                or not team["invite_code"].strip()
                or not isinstance(team.get("member_count"), int)
                or isinstance(team["member_count"], bool)
                or team["member_count"] < 1
            ):
                raise ValueError("팀 기록 파일에 올바르지 않은 팀 정보가 있습니다.")

        invite_codes = [team["invite_code"] for team in self.teams.values()]
        if len(invite_codes) != len(set(invite_codes)):
            raise ValueError("팀 기록 파일에 중복된 초대 코드가 있습니다.")

        for day_key, day_records in self.records.items():
            try:
                date.fromisoformat(day_key)
            except (TypeError, ValueError):
                raise ValueError("팀 기록 파일에 올바르지 않은 날짜가 있습니다.")
            if not isinstance(day_records, dict):
                raise ValueError("팀 기록 파일에 올바르지 않은 미션 데이터가 있습니다.")
            for team_id, record in day_records.items():
                if (
                    team_id not in self.teams
                    or not isinstance(record, dict)
                    or not isinstance(record.get("mission"), str)
                    or not record["mission"].strip()
                    or not isinstance(record.get("completed"), bool)
                ):
                    raise ValueError("팀 기록 파일에 올바르지 않은 미션 데이터가 있습니다.")
        return migrated

    def create_team(self, name: str):
        team_name = name.strip()
        if not team_name:
            raise ValueError("팀 이름을 입력해 주세요.")

        team_id = uuid.uuid4().hex
        self.teams[team_id] = {
            "name": team_name,
            "invite_code": self._new_invite_code(),
            "member_count": 1,
        }
        try:
            self._save()
        except OSError:
            del self.teams[team_id]
            raise
        return team_id

    def join_team(self, invite_code: str):
        code = invite_code.strip().upper()
        if not code:
            raise ValueError("초대 코드를 입력해 주세요.")

        team_id = next(
            (
                candidate_id
                for candidate_id, team in self.teams.items()
                if team["invite_code"] == code
            ),
            None,
        )
        if team_id is None:
            raise ValueError("초대 코드와 일치하는 팀이 없습니다.")

        team = self.teams[team_id]
        team["member_count"] += 1
        try:
            self._save()
        except OSError:
            team["member_count"] -= 1
            raise
        return team_id

    def get_daily_mission(self, team_id: str, day: date):
        if team_id not in self.teams:
            raise ValueError("선택한 팀을 찾을 수 없습니다.")

        day_key = day.isoformat()
        day_records = self.records.setdefault(day_key, {})
        if team_id not in day_records:
            day_records[team_id] = {
                "mission": random.choice(self.missions),
                "completed": False,
            }
            try:
                self._save()
            except OSError:
                del day_records[team_id]
                if not day_records:
                    del self.records[day_key]
                raise
        return day_records[team_id]

    def complete(self, team_id: str, day: date):
        record = self.get_daily_mission(team_id, day)
        was_completed = record["completed"]
        record["completed"] = True
        try:
            self._save()
        except OSError:
            record["completed"] = was_completed
            raise

    def get_team_history(self, team_id: str):
        if team_id not in self.teams:
            raise ValueError("선택한 팀을 찾을 수 없습니다.")
        history = []
        for day_key, day_records in self.records.items():
            record = day_records.get(team_id)
            if record is not None:
                history.append((date.fromisoformat(day_key), record))
        return sorted(history, key=lambda item: item[0], reverse=True)

    def _new_invite_code(self):
        used_codes = {
            team["invite_code"].upper()
            for team in self.teams.values()
            if isinstance(team, dict) and isinstance(team.get("invite_code"), str)
        }
        while True:
            code = secrets.token_hex(4).upper()
            if code not in used_codes:
                return code

    def _save(self):
        self.path.parent.mkdir(parents=True, exist_ok=True)
        temporary_path = self.path.with_suffix(self.path.suffix + ".tmp")
        with temporary_path.open("w", encoding="utf-8") as file:
            json.dump(
                {"teams": self.teams, "records": self.records},
                file,
                ensure_ascii=False,
                indent=2,
            )
        temporary_path.replace(self.path)


class TeamMissionTab(ttk.Frame):
    def __init__(self, parent, path: Path, missions):
        super().__init__(parent, padding=18)
        self.store = TeamMissionStore(path, missions)
        self.today = date.today()
        self.selected_team_id = None

        self._build()
        self._refresh_teams()

    def _build(self):
        self.pages = ttk.Notebook(self)
        self.mission_page = ttk.Frame(self.pages, padding=12)
        self.history_page = ttk.Frame(self.pages, padding=12)
        self.pages.add(self.mission_page, text="팀 미션")
        self.pages.add(self.history_page, text="팀 미션 기록")
        self.pages.pack(fill="both", expand=True)
        self._build_mission_page()
        self._build_history_page()

    def _build_mission_page(self):
        ttk.Label(
            self.mission_page, text="팀별 미션", font=("맑은 고딕", 20, "bold")
        ).pack(anchor="w", pady=(0, 12))

        create_frame = ttk.LabelFrame(
            self.mission_page, text="새 팀 만들기", padding=12
        )
        create_frame.pack(fill="x", pady=(0, 14))
        ttk.Label(create_frame, text="팀 이름").grid(row=0, column=0, sticky="w")
        self.team_name_entry = ttk.Entry(create_frame)
        self.team_name_entry.grid(row=0, column=1, padx=(8, 12), sticky="ew")
        ttk.Button(
            create_frame, text="팀 생성", command=self._create_team
        ).grid(row=0, column=2)
        create_frame.grid_columnconfigure(1, weight=1)

        join_frame = ttk.LabelFrame(
            self.mission_page, text="초대 코드로 팀 합류", padding=12
        )
        join_frame.pack(fill="x", pady=(0, 14))
        ttk.Label(join_frame, text="초대 코드").grid(row=0, column=0, sticky="w")
        self.invite_entry = ttk.Entry(join_frame)
        self.invite_entry.grid(row=0, column=1, padx=(8, 12), sticky="ew")
        ttk.Button(
            join_frame, text="팀 합류", command=self._join_team
        ).grid(row=0, column=2)
        join_frame.grid_columnconfigure(1, weight=1)

        content = ttk.Frame(self.mission_page)
        content.pack(fill="both", expand=True)
        team_list_frame = ttk.LabelFrame(content, text="팀 목록", padding=8)
        team_list_frame.pack(side="left", fill="y")
        self.team_list = tk.Listbox(
            team_list_frame, width=24, height=16, exportselection=False
        )
        self.team_list.pack(fill="both", expand=True)
        self.team_list.bind("<<ListboxSelect>>", self._select_team)

        detail = ttk.LabelFrame(
            content, text="오늘의 팀 미션", padding=(18, 14)
        )
        detail.pack(side="left", fill="both", expand=True, padx=(16, 0))
        self.team_label = ttk.Label(
            detail, text="팀을 선택하거나 새 팀을 만들어 주세요.",
            font=("맑은 고딕", 14, "bold"),
        )
        self.team_label.pack(anchor="w", pady=(0, 10))
        self.member_count_label = ttk.Label(
            detail, text="", wraplength=430, justify="left"
        )
        self.member_count_label.pack(anchor="w", pady=(0, 12))
        code_frame = ttk.Frame(detail)
        code_frame.pack(anchor="w", fill="x", pady=(0, 18))
        self.invite_code_label = ttk.Label(
            code_frame, text="", font=("맑은 고딕", 11, "bold")
        )
        self.invite_code_label.pack(side="left")
        self.copy_code_button = ttk.Button(
            code_frame, text="초대 코드 복사", command=self._copy_invite_code
        )
        self.copy_code_button.pack(side="left", padx=(12, 0))
        self.copy_code_button.configure(state="disabled")
        self.mission_label = ttk.Label(
            detail, text="", font=("맑은 고딕", 17), wraplength=430
        )
        self.mission_label.pack(anchor="w", pady=(0, 12))
        self.status_label = ttk.Label(detail, text="")
        self.status_label.pack(anchor="w", pady=(0, 8))
        self.complete_button = ttk.Button(
            detail, text="팀 미션 완료!", command=self._complete_mission
        )
        self.complete_button.pack(anchor="w")
        self.complete_button.configure(state="disabled")

    def _build_history_page(self):
        selector = ttk.Frame(self.history_page)
        selector.pack(fill="x", pady=(0, 8))
        ttk.Label(selector, text="팀 선택").pack(side="left")
        self.history_team_combo = ttk.Combobox(selector, state="readonly")
        self.history_team_combo.pack(side="left", fill="x", expand=True, padx=(8, 0))
        self.history_team_combo.bind(
            "<<ComboboxSelected>>", self._select_history_team
        )
        self.monthly_history = MonthlyMissionHistory(
            self.history_page, "팀 미션 기록"
        )
        self.monthly_history.pack(fill="both", expand=True)

    def _create_team(self):
        try:
            team_id = self.store.create_team(self.team_name_entry.get())
        except (OSError, ValueError) as error:
            messagebox.showerror("팀 추가 오류", f"팀을 저장하지 못했습니다.\n{error}")
            return

        self.team_name_entry.delete(0, tk.END)
        self._refresh_teams(team_id)

    def _join_team(self):
        try:
            team_id = self.store.join_team(self.invite_entry.get())
        except (OSError, ValueError) as error:
            messagebox.showerror("팀 합류 오류", f"팀에 합류하지 못했습니다.\n{error}")
            return

        self.invite_entry.delete(0, tk.END)
        self._refresh_teams(team_id)
        messagebox.showinfo(
            "팀 합류", f"{self.store.teams[team_id]['name']} 팀에 합류했습니다."
        )

    def _copy_invite_code(self):
        if self.selected_team_id is None:
            return
        code = self.store.teams[self.selected_team_id]["invite_code"]
        self.clipboard_clear()
        self.clipboard_append(code)

    def _refresh_teams(self, selected_team_id=None):
        self.team_ids = list(self.store.teams)
        self.team_list.delete(0, tk.END)
        for team_id in self.team_ids:
            team = self.store.teams[team_id]
            self.team_list.insert(
                tk.END, f"{team['name']} ({team['member_count']}명)"
            )

        if selected_team_id is None:
            selected_team_id = self.selected_team_id
        if selected_team_id in self.team_ids:
            index = self.team_ids.index(selected_team_id)
            self.team_list.selection_set(index)
            self.team_list.activate(index)
            self._show_team(selected_team_id)
        elif self.team_ids:
            self.team_list.selection_set(0)
            self._show_team(self.team_ids[0])
        else:
            self.selected_team_id = None
            self.team_label.configure(text="팀을 선택하거나 새 팀을 만들어 주세요.")
            self.member_count_label.configure(text="")
            self.invite_code_label.configure(text="")
            self.copy_code_button.configure(state="disabled")
            self.mission_label.configure(text="")
            self.status_label.configure(text="")
            self.complete_button.configure(state="disabled")
        self._refresh_history_teams(selected_team_id)

    def _select_team(self, _event):
        selection = self.team_list.curselection()
        if selection:
            self._show_team(self.team_ids[selection[0]])

    def _show_team(self, team_id):
        self.selected_team_id = team_id
        team = self.store.teams[team_id]
        self.team_label.configure(text=team["name"])
        self.member_count_label.configure(
            text=f"참여 인원: {team['member_count']}명"
        )
        self.invite_code_label.configure(text=f"초대 코드: {team['invite_code']}")
        self.copy_code_button.configure(state="normal")
        try:
            record = self.store.get_daily_mission(team_id, self.today)
        except (OSError, ValueError) as error:
            messagebox.showerror(
                "미션 불러오기 오류", f"팀 미션을 불러오지 못했습니다.\n{error}"
            )
            self.mission_label.configure(text="")
            self.status_label.configure(text="")
            self.complete_button.configure(state="disabled")
            return

        self.mission_label.configure(text=record["mission"])
        completed = record["completed"]
        self.status_label.configure(
            text="팀 미션을 완료했어요! 🎉" if completed else "아직 완료하지 않았어요."
        )
        self.complete_button.configure(
            state="disabled" if completed else "normal"
        )
        self._refresh_history_teams(team_id)

    def _complete_mission(self):
        if self.selected_team_id is None:
            return
        try:
            self.store.complete(self.selected_team_id, self.today)
        except (OSError, ValueError) as error:
            messagebox.showerror(
                "저장 오류", f"팀 미션을 완료 처리하지 못했습니다.\n{error}"
            )
            return
        self._show_team(self.selected_team_id)

    def _refresh_history_teams(self, selected_team_id=None):
        self.history_team_ids = list(self.store.teams)
        labels = [
            f"{self.store.teams[team_id]['name']} "
            f"({self.store.teams[team_id]['member_count']}명)"
            for team_id in self.history_team_ids
        ]
        self.history_team_combo.configure(values=labels)
        if not self.history_team_ids:
            self.history_team_combo.set("")
            self._show_history_records(None)
            return

        if selected_team_id not in self.history_team_ids:
            selected_team_id = self.history_team_ids[0]
        index = self.history_team_ids.index(selected_team_id)
        self.history_team_combo.current(index)
        self._show_history_records(selected_team_id)

    def _select_history_team(self, _event):
        index = self.history_team_combo.current()
        if 0 <= index < len(self.history_team_ids):
            self._show_history_records(self.history_team_ids[index])

    def _show_history_records(self, team_id):
        if team_id is None:
            self.monthly_history.refresh({})
            return

        records = {
            day.isoformat(): record
            for day, record in self.store.get_team_history(team_id)
        }
        self.monthly_history.refresh(records)
