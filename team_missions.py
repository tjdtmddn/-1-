import json
import random
import secrets
import uuid
from datetime import date
from pathlib import Path


class TeamMissionStore:
    def __init__(self, path: Path, missions):
        self.path = Path(path)
        self.missions = tuple(missions)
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
        day_records = self.records.get(day_key, {})
        if team_id not in day_records:
            if not self.missions:
                return {}
            self.records[day_key] = day_records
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
        if not record:
            raise ValueError("추첨할 수 있는 활성 팀 미션이 없습니다.")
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
