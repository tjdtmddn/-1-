"""Shared teams, invite codes and per-member mission completion."""

from datetime import date, datetime, timedelta, timezone
import json
import re
import secrets

from missions import TEAM_MISSIONS


TEAM_LOCK = "@shared-teams"
MAX_TEAMS = 25
MAX_MEMBERS = 100
TEAM_ID = re.compile(r"[0-9a-f]{32}")
INVITE = re.compile(r"[0-9A-F]{16}")
LEGACY_INVITE = re.compile(r"[0-9A-F]{8,32}")
MONTH = re.compile(r"\d{4}-(?:0[1-9]|1[0-2])")
SEOUL = timezone(timedelta(hours=9))


class TeamActionError(ValueError):
    pass


def _name(value, limit, prompt):
    if not isinstance(value, str) or any(ord(character) < 32 for character in value):
        raise TeamActionError(prompt)
    name = " ".join(value.split())
    if not 1 <= len(name) <= limit:
        raise TeamActionError(prompt)
    return name


class SharedTeamStore:
    def __init__(self, storage):
        self.storage = storage
        with storage._transaction() as execute:
            execute("""
                CREATE TABLE IF NOT EXISTS shared_team (
                    team_id TEXT PRIMARY KEY,
                    name TEXT NOT NULL,
                    owner TEXT NOT NULL,
                    invite_code TEXT UNIQUE NOT NULL
                )
            """)
            execute("""
                CREATE TABLE IF NOT EXISTS shared_team_member (
                    team_id TEXT NOT NULL,
                    profile TEXT NOT NULL,
                    name TEXT NOT NULL,
                    name_key TEXT NOT NULL,
                    PRIMARY KEY (team_id, profile),
                    UNIQUE (team_id, name_key)
                )
            """)
            execute("CREATE INDEX IF NOT EXISTS shared_team_member_profile ON shared_team_member (profile)")
            execute("""
                CREATE TABLE IF NOT EXISTS shared_team_mission (
                    team_id TEXT NOT NULL,
                    day TEXT NOT NULL,
                    mission TEXT NOT NULL,
                    PRIMARY KEY (team_id, day)
                )
            """)
            execute("""
                CREATE TABLE IF NOT EXISTS shared_team_completion (
                    team_id TEXT NOT NULL,
                    day TEXT NOT NULL,
                    profile TEXT NOT NULL,
                    PRIMARY KEY (team_id, day, profile)
                )
            """)
            execute("""
                CREATE TABLE IF NOT EXISTS shared_team_legacy_invite (
                    team_id TEXT NOT NULL,
                    invite_code TEXT NOT NULL,
                    PRIMARY KEY (team_id, invite_code)
                )
            """)

    def perform(self, profile, payload, *, today=None):
        if not isinstance(payload, dict):
            raise TeamActionError("팀 요청을 확인해 주세요.")
        today = today or datetime.now(SEOUL).date()
        day = today.isoformat()
        action, selected = payload.get("action"), payload.get("teamId", "")
        month = payload.get("month") or day[:7]
        if (action not in ("list", "create", "join", "complete", "migrate") or not isinstance(selected, str)
                or (selected and not TEAM_ID.fullmatch(selected)) or not isinstance(month, str)
                or not MONTH.fullmatch(month) or month.startswith("0000")):
            raise TeamActionError("팀 요청을 확인해 주세요.")

        with self.storage._transaction(TEAM_LOCK) as execute:
            if action == "create":
                selected = self._create(execute, profile, payload)
            elif action == "join":
                selected = self._join(execute, profile, payload)
            elif action == "migrate":
                selected = self._migrate(execute, profile, payload)

            teams = {
                team_id: (name, owner, invite)
                for team_id, name, owner, invite in execute(
                    "SELECT t.team_id, t.name, t.owner, t.invite_code FROM shared_team t "
                    "JOIN shared_team_member m ON m.team_id = t.team_id WHERE m.profile = ? "
                    "ORDER BY t.name, t.team_id", (profile,)
                )
            }
            if selected and selected not in teams:
                raise TeamActionError("가입한 팀만 볼 수 있어요.")
            if action == "complete" and not selected:
                raise TeamActionError("완료할 팀을 선택해 주세요.")
            selected = selected or next(iter(teams), "")
            state = {"teams": [{"teamId": key, "name": row[0]} for key, row in teams.items()],
                     "selected": selected, "date": day, "month": month,
                     "monthTitle": f"{int(month[:4])}년 {int(month[5:])}월", "monthly": [],
                     "completedCount": 0, "memberCount": 0, "memberStatuses": []}
            if not selected:
                return state
            name, owner, invite = teams[selected]
            custom_missions = self._validate_missions(payload["missions"]) if "missions" in payload else None
            mission = self._daily_mission(execute, selected, owner, day, custom_missions)
            if action == "complete":
                if payload.get("date") != day or not mission:
                    raise TeamActionError("오늘의 팀 미션을 새로 확인해 주세요.")
                execute("INSERT INTO shared_team_completion VALUES (?, ?, ?) "
                        "ON CONFLICT (team_id, day, profile) DO NOTHING", (selected, day, profile))
            return self._read(execute, state, selected, profile, name, invite, mission)

    @staticmethod
    def _create(execute, profile, payload):
        team_id = payload.get("requestId")
        if not isinstance(team_id, str) or not TEAM_ID.fullmatch(team_id):
            raise TeamActionError("팀 생성 요청을 다시 시도해 주세요.")
        name = _name(payload.get("value"), 40, "팀 이름을 1~40자로 입력해 주세요.")
        member = _name(payload.get("memberName"), 24, "팀에서 사용할 이름을 1~24자로 입력해 주세요.")
        existing = execute("SELECT owner, name FROM shared_team WHERE team_id = ?", (team_id,)).fetchone()
        if existing:
            if tuple(existing) == (profile, name):
                return team_id
            raise TeamActionError("팀 생성 요청을 다시 시도해 주세요.")
        SharedTeamStore._check_team_limit(execute, profile)
        execute("INSERT INTO shared_team VALUES (?, ?, ?, ?)", (team_id, name, profile, secrets.token_hex(8).upper()))
        execute("INSERT INTO shared_team_member VALUES (?, ?, ?, ?)", (team_id, profile, member, member.casefold()))
        return team_id

    @staticmethod
    def _join(execute, profile, payload):
        code = payload.get("value")
        if not isinstance(code, str) or not INVITE.fullmatch(code.strip().upper()):
            raise TeamActionError("공용 팀 초대 코드를 확인해 주세요.")
        match = execute("SELECT team_id FROM shared_team WHERE invite_code = ?", (code.strip().upper(),)).fetchone()
        if match is None:
            raise TeamActionError("초대 코드에 해당하는 팀을 찾지 못했어요.")
        team_id = match[0]
        exists = execute("SELECT 1 FROM shared_team_member WHERE team_id = ? AND profile = ?",
                         (team_id, profile)).fetchone()
        if exists:
            return team_id
        SharedTeamStore._check_team_limit(execute, profile)
        if execute("SELECT COUNT(*) FROM shared_team_member WHERE team_id = ?", (team_id,)).fetchone()[0] >= MAX_MEMBERS:
            raise TeamActionError("팀 인원이 가득 찼어요.")
        member = _name(payload.get("memberName"), 24, "팀에서 사용할 이름을 1~24자로 입력해 주세요.")
        if execute("SELECT 1 FROM shared_team_member WHERE team_id = ? AND name_key = ?",
                   (team_id, member.casefold())).fetchone():
            raise TeamActionError("팀에서 이미 사용 중인 이름이에요.")
        execute("INSERT INTO shared_team_member VALUES (?, ?, ?, ?)", (team_id, profile, member, member.casefold()))
        return team_id

    @staticmethod
    def _migrate(execute, profile, payload):
        team_id = payload.get("teamId")
        if not isinstance(team_id, str) or not TEAM_ID.fullmatch(team_id):
            raise TeamActionError("팀 기록을 이전할 수 없어요.")
        legacy_invite = payload.get("legacyInvite")
        if (not isinstance(legacy_invite, str)
                or not LEGACY_INVITE.fullmatch(legacy_invite.strip().upper())):
            raise TeamActionError("기존 초대 코드를 확인할 수 없어 팀을 이전하지 못했어요.")
        name = _name(payload.get("value"), 40, "팀 이름을 1~40자로 입력해 주세요.")
        member = _name(payload.get("memberName"), 24, "팀에서 사용할 이름을 1~24자로 입력해 주세요.")
        existing = execute(
            "SELECT owner, name FROM shared_team WHERE team_id = ?", (team_id,)
        ).fetchone()
        if existing is None:
            SharedTeamStore._check_team_limit(execute, profile)
            execute(
                "INSERT INTO shared_team VALUES (?, ?, ?, ?)",
                (team_id, name, profile, secrets.token_hex(8).upper()),
            )
            execute(
                "INSERT INTO shared_team_member VALUES (?, ?, ?, ?)",
                (team_id, profile, member, member.casefold()),
            )
            execute(
                "INSERT INTO shared_team_legacy_invite VALUES (?, ?)",
                (team_id, legacy_invite.strip().upper()),
            )
        else:
            alias = execute(
                "SELECT 1 FROM shared_team_legacy_invite "
                "WHERE team_id = ? AND invite_code = ?",
                (team_id, legacy_invite.strip().upper()),
            ).fetchone()
            if tuple(existing) != (profile, name) and alias is None:
                raise TeamActionError("이 팀 기록은 다른 계정에서 이미 이전했어요.")
            member_row = execute(
                "SELECT 1 FROM shared_team_member WHERE team_id = ? AND profile = ?",
                (team_id, profile),
            ).fetchone()
            if member_row is None:
                SharedTeamStore._check_team_limit(execute, profile)
                if execute(
                    "SELECT COUNT(*) FROM shared_team_member WHERE team_id = ?",
                    (team_id,),
                ).fetchone()[0] >= MAX_MEMBERS:
                    raise TeamActionError("팀 인원이 가득 찼어요.")
                if execute(
                    "SELECT 1 FROM shared_team_member WHERE team_id = ? AND name_key = ?",
                    (team_id, member.casefold()),
                ).fetchone():
                    raise TeamActionError("팀에서 이미 사용 중인 이름이에요.")
                execute(
                    "INSERT INTO shared_team_member VALUES (?, ?, ?, ?)",
                    (team_id, profile, member, member.casefold()),
                )
            execute(
                "INSERT INTO shared_team_legacy_invite VALUES (?, ?) "
                "ON CONFLICT (team_id, invite_code) DO NOTHING",
                (team_id, legacy_invite.strip().upper()),
            )

        records = payload.get("records", [])
        if not isinstance(records, list) or len(records) > 5000:
            raise TeamActionError("팀 기록을 이전할 수 없어요.")
        for record in records:
            if not isinstance(record, dict):
                raise TeamActionError("팀 기록을 이전할 수 없어요.")
            day, mission, completed = (
                record.get("date"),
                record.get("mission"),
                record.get("completed"),
            )
            try:
                valid_day = date.fromisoformat(day).isoformat() == day
            except (TypeError, ValueError):
                valid_day = False
            if (not valid_day or not isinstance(mission, str)
                    or not 1 <= len(mission.strip()) <= 120
                    or not isinstance(completed, bool)):
                raise TeamActionError("팀 기록을 이전할 수 없어요.")
            execute(
                "INSERT INTO shared_team_mission VALUES (?, ?, ?) "
                "ON CONFLICT (team_id, day) DO NOTHING",
                (team_id, day, mission.strip()),
            )
            if completed:
                execute(
                    "INSERT INTO shared_team_completion VALUES (?, ?, ?) "
                    "ON CONFLICT (team_id, day, profile) DO NOTHING",
                    (team_id, day, profile),
                )
        return team_id

    @staticmethod
    def _check_team_limit(execute, profile):
        count = execute("SELECT COUNT(*) FROM shared_team_member WHERE profile = ?", (profile,)).fetchone()[0]
        if count >= MAX_TEAMS:
            raise TeamActionError("참여할 수 있는 팀 수에 도달했어요.")

    @staticmethod
    def _daily_mission(execute, team_id, owner, day, missions=None):
        row = execute("SELECT mission FROM shared_team_mission WHERE team_id = ? AND day = ?",
                      (team_id, day)).fetchone()
        if row:
            return row[0]
        if missions is not None:
            choices = missions
        else:
            catalog = execute("SELECT entries FROM sync_mission_catalog WHERE profile = ?", (owner,)).fetchone()
            if catalog is None:
                choices = [mission.content for mission in TEAM_MISSIONS]
            else:
                choices = [entry["content"] for entry in json.loads(catalog[0]).values()
                           if entry["active"] and entry["missionType"] == "team"]
        if not choices:
            return ""
        mission = secrets.choice(choices)
        execute("INSERT INTO shared_team_mission VALUES (?, ?, ?)", (team_id, day, mission))
        return mission

    @staticmethod
    def _validate_missions(value):
        if not isinstance(value, list) or len(value) > 500:
            raise TeamActionError("팀 미션 목록을 확인해 주세요.")
        missions = []
        for mission in value:
            if not isinstance(mission, str) or not 1 <= len(mission.strip()) <= 120:
                raise TeamActionError("팀 미션 목록을 확인해 주세요.")
            if mission.strip() not in missions:
                missions.append(mission.strip())
        return missions

    @staticmethod
    def _read(execute, state, team_id, profile, name, invite, mission):
        members = list(execute(
            "SELECT m.profile, m.name, c.profile FROM shared_team_member m LEFT JOIN shared_team_completion c "
            "ON m.team_id = c.team_id AND m.profile = c.profile AND c.day = ? "
            "WHERE m.team_id = ? ORDER BY m.name, m.profile", (state["date"], team_id)
        ))
        monthly = [
            {"date": day, "mission": content, "completed": completed is not None}
            for day, content, completed in execute(
                "SELECT m.day, m.mission, c.profile FROM shared_team_mission m LEFT JOIN shared_team_completion c "
                "ON m.team_id = c.team_id AND m.day = c.day AND c.profile = ? "
                "WHERE m.team_id = ? AND substr(m.day, 1, 7) = ? ORDER BY m.day DESC",
                (profile, team_id, state["month"]),
            )
        ]
        return {**state, "name": name, "inviteCode": invite, "mission": mission, "memberCount": len(members),
                "memberStatuses": [{"name": label, "completed": completed is not None, "self": member == profile}
                                   for member, label, completed in members],
                "completed": any(member == profile and done is not None for member, _, done in members),
                "monthly": monthly, "completedCount": sum(entry["completed"] for entry in monthly)}
