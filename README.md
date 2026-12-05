# -1-

## 하루 랜덤 미션 생성기

Windows 배포 폴더에서 `하루 랜덤 미션.exe`를 더블클릭하면 앱이 열립니다. 실행 파일과 `runtime` 폴더는 같은 위치에 두세요. 이전 PC 앱의 데이터를 옮길 때는 앱을 종료한 뒤 기존 폴더에 있는 `mission_data.json`, `daily_missions.sqlite3`, `team_mission_data.json`을 새 실행 파일 옆에 복사합니다.

### 소스 코드에서 실행

Python 3.10 이상이 필요합니다. 데스크톱 앱은 PySide6와 Qt Quick(QML)을 사용합니다. 프로젝트 폴더에서 다음 명령을 실행합니다.

```powershell
python -m pip install -r requirements.txt
python app.py
```

PowerShell에서 프로젝트 가상 환경을 사용 중이면 활성화 과정 없이 아래처럼 직접 실행할 수 있습니다.

```powershell
.\.venv\Scripts\python.exe app.py
```

기존 터미널 버전은 `python main.py`로 실행할 수 있으며, 두 버전은 추첨·완료 기록용 `mission_data.json`과 미션 목록용 `daily_missions.sqlite3`를 공유합니다.

- **오늘의 미션**에서 난이도를 선택해 추첨합니다. 결과 화면의 사진 인증으로 미션을 완료할 수 있습니다.
- 화면 상단 **설정**에서 주사위 굴리기, 공 뽑기, 복권 긁기 중 추첨 모션을 선택할 수 있습니다. 기본은 주사위 굴리기이며 선택은 재실행 후에도 유지됩니다.
- **오늘의 미션**에서 개인 미션과 팀 미션을 각각 선택해 같은 날 하나씩 추첨할 수 있습니다. 각 미션의 완료 여부는 별도로 저장됩니다. 관리자는 완료 전 미션의 난이도를 선택해 다시 뽑을 수 있습니다.
- 기본 팀 미션 50개를 제공하며, 관리자는 미션 목록에서 추가·수정·비활성화할 수 있습니다.
- 기존 미션 목록과 미션 기록은 개인 미션으로 취급됩니다.
- 미션을 완료하면 누적 완료 수, 연속 완료일, 어려움 미션 완료 수, 월간 완료 수에 따라 칭호를 획득합니다. 오늘 화면에서 최근 획득 칭호를 확인하고, 칭호 목록에서 표시할 칭호를 선택할 수 있습니다. 선택은 `daily_missions.sqlite3`에 저장됩니다.
- 관리자 인증 후 **미션 목록**의 **칭호 관리**에서 칭호를 추가·수정·삭제할 수 있습니다. 이름, 설명, 획득 조건, 기준 횟수를 설정하며, 변경 사항은 기존 완료 기록에도 다시 적용됩니다.
- **미션 목록**에서 개인·팀 미션을 구분해 확인할 수 있습니다. 미션 추가·수정·삭제와 미션 종류 지정은 관리자 PIN 인증 후에만 가능합니다. 기본 PIN은 `1234`이며, 배포 환경에서는 아래 환경 변수로 변경할 수 있습니다.
- 관리자는 미션을 추가·수정·삭제하고 수정 화면에서 활성화 여부를 바꿀 수 있습니다. 활성화된 미션만 새 추첨에 사용되며, 기존 추첨과 완료 기록은 유지됩니다.
- **기록**에서 월별 달력과 연별 기록을 전환해 볼 수 있습니다. 선택 기간의 미션 수, 완료 수, 완료율과 날짜별 기록을 확인하고, 연별 화면에서는 월별 요약을 선택해 해당 월로 이동할 수 있습니다.
- **팀**에서 팀을 생성하고 초대 코드를 복사하거나 입력할 수 있습니다. 팀별 오늘의 미션을 완료하고 월별 기록을 조회할 수 있습니다. 팀 데이터는 기기의 `team_mission_data.json`에 저장되며, 초대 코드는 같은 저장 파일에 있는 팀에 합류할 때 사용됩니다.

```powershell
$env:DAILY_MISSION_ADMIN_PIN = "본인_4~8자리_PIN"
python app.py
```

PIN은 공백 없이 숫자 4~8자리여야 합니다. 유효하지 않은 값은 기본 PIN으로 대체됩니다. PIN은 계속 틀리면 현재 앱 세션에서 추가 시도가 차단되며, 앱을 다시 시작하면 인증을 다시 확인합니다.

### 온라인 AI 사진 인증

**설정 → AI 사진 인증 QR 등록**에서 팀 관리자가 발급한 QR을 촬영합니다. Windows에서는 QR 이미지 파일도 선택할 수 있습니다. QR 사진은 기기에서 읽고, 서버에는 등록 코드만 보냅니다. 기기당 한 번 등록하면 이후에는 **오늘의 미션 → 사진으로 인증**에서 촬영할 때마다 앱이 토큰을 자동으로 보냅니다. 안드로이드는 사진 촬영으로 미션을 인증하고, Windows는 파일 선택도 지원합니다. 온라인 AI가 명확한 **완료**를 판정했을 때 해당 미션을 완료 처리합니다.

관리자는 아래 명령으로 등록할 기기마다 PNG를 하나씩 발급합니다. PNG는 해당 기기의 사용자에게 개별 전달합니다.

```powershell
python -m pip install "qrcode[pil]"
python create_photo_qr.py "$env:USERPROFILE\Downloads\daily-mission-device-1.png"
```

Render의 `DAILY_MISSION_PHOTO_INVITES`에 발급 명령이 출력한 지문값을 공백이나 줄바꿈으로 구분해 저장합니다. 서버는 `DAILY_MISSION_SYNC_DATABASE_URL`의 PostgreSQL에 지문과 등록 상태를 저장합니다. 로컬 서버에서는 `DAILY_MISSION_PHOTO_REGISTRATION_DB`로 SQLite 파일을 지정할 수 있습니다. QR을 사용한 기기에서 연결 오류가 나면 같은 QR로 다시 시도할 수 있습니다. 다른 기기에 이미 등록한 QR은 새 기기에서 사용할 수 없습니다. 해당 지문을 Render 환경 변수에서 제거하고 재배포하면 연결된 기기의 토큰도 폐기됩니다.

Render에 `OPENAI_API_KEY`와 기존 서버의 `DAILY_MISSION_VERIFY_TOKEN`을 그대로 설정합니다. 서버의 `DAILY_MISSION_VERIFY_PUBLIC_LIMIT` 기본값 `0`으로 QR 등록 기기와 기존 인증 토큰을 사용하는 요청을 허용합니다. 로컬 테스트에서는 앱 실행 전에 `DAILY_MISSION_VERIFY_URL=http://127.0.0.1:8765/verify`를 설정할 수 있습니다. 안드로이드는 공개 HTTPS 주소를 사용합니다.

### 안드로이드 앱 내 업데이트

설정에서 **업데이트 확인**을 누르거나 앱에 새 버전이 표시되면 **업데이트**를 누릅니다. 앱이 APK를 내려받아 크기와 SHA-256을 확인한 뒤 안드로이드 설치 화면을 엽니다. 처음에는 이 앱의 설치를 허용하고 안드로이드가 띄우는 설치 확인을 진행합니다. 설치가 끝나면 앱이 다시 열리며, 기기에서 자동으로 여는 것을 제한하면 설치 화면에서 **열기**를 누릅니다.

배포할 때는 기존 앱과 동일한 키로 서명하고 버전 코드가 더 높은 APK를 `v<버전>` 공개 릴리즈에 `daily-mission-android.apk`라는 이름으로 첨부합니다. 같은 릴리즈에 Windows ZIP도 첨부할 수 있습니다. 앱은 GitHub가 제공하는 APK의 SHA-256과 버전, 서명을 확인합니다.

### Windows 앱 내 업데이트

설정의 **업데이트 확인**에서 새 버전이 표시되면 **업데이트**를 누릅니다. 앱이 배포 ZIP을 내려받아 검증하고 종료한 뒤, 실행 파일과 `runtime` 폴더를 교체해 다시 엽니다. 미션 기록과 개인 설정은 그대로 사용합니다. 새 앱을 여는 데 실패하면 이전 실행 파일과 실행 폴더를 복원합니다.

배포할 때는 Windows에서 `python -m pip install -r requirements.txt pyinstaller`를 실행한 뒤 `python build_windows.py`로 빌드합니다. 생성된 `daily-mission-windows-x64.zip` 파일을 APK와 같은 `v<버전>` 공개 릴리즈에 첨부합니다. 이 업데이트 방식은 공통 태그를 지원하는 0.1.10 Windows 앱부터 사용할 수 있습니다.

### PC와 안드로이드의 미션·칭호·공용 팀 동기화

PC와 휴대폰에서 **설정 → 미션과 칭호 동기화**를 열고 같은 사용자용 연결 코드를 입력합니다. 추첨·완료 기록, 미션 목록과 활성 상태, 대표 칭호 및 칭호 설정을 공유합니다. 미션 목록을 변경하려면 앱에서 관리자 PIN으로 잠금을 해제합니다. 같은 미션을 동시에 다르게 수정하면 서버에 먼저 반영된 내용을 적용하고, 다른 수정은 기기의 SQLite에 백업합니다. 목록에서 삭제한 미션의 과거 추첨·완료 기록은 계속 볼 수 있습니다. 앱 종료 시 연결 코드는 세션에서 제거됩니다.

동기화 연결 후 **팀** 탭에서 표시 이름을 입력하고 팀을 만들거나 공용 초대 코드로 가입합니다. 팀원마다 자신의 연결 코드를 사용하고, 한 팀원의 PC와 휴대폰은 그 팀원이 가진 같은 연결 코드를 사용합니다. 공용 팀은 한국 날짜를 기준으로 팀장의 활성 팀 미션 목록에서 하루 한 번 추첨합니다. 각 팀원이 완료를 기록하면 다른 팀원도 상태를 볼 수 있습니다. 이전에 기기에서 만든 팀과 기록은 동기화 연결을 해제했을 때 볼 수 있습니다. 여러 기기에서 함께 사용할 팀은 공용 팀을 만들어 새 초대 코드를 공유합니다.

공용 서버에는 지속 저장소의 PostgreSQL 연결 주소를 `DAILY_MISSION_SYNC_DATABASE_URL`로 지정합니다. `DAILY_MISSION_SYNC_PROFILES`는 `{"<프로필 ID>":"<연결 코드>"}` 형식의 비공개 환경 변수입니다. 연결 코드는 `python -c "import secrets; print(secrets.token_urlsafe(24))"`로 만들 수 있습니다. 같은 사용자의 기기에서만 코드를 공유하고, 코드를 바꿀 때는 프로필 ID를 유지합니다. Render와 같은 지역의 Render PostgreSQL을 사용한다면 내부 연결 주소를 사용합니다.

Render에 동기화 서버 코드를 배포한 후 `/health`가 응답하고 `/sync/v1/status`에서 `"enabled": true`가 나오는지 확인합니다. 그런 다음 테스트용 연결 코드로 추첨, 완료, 칭호, 목록과 팀 업무를 확인합니다. 동기화 저장소가 준비되지 않은 동안에도 사진 인증 서버는 실행됩니다.

GitHub에서는 두 플랫폼의 파일을 같은 공개 릴리즈 `v<버전>`에 첨부합니다. 첨부 파일 이름은 `daily-mission-android.apk`와 `daily-mission-windows-x64.zip`입니다.

### 미션 기록과 칭호 동기화 로컬 테스트

동기화 테스트 서버는 같은 컴퓨터에서만 연결할 수 있습니다. 두 테스트 클라이언트가 같은 코드를 입력하면 추첨 날짜, 미션 내용과 난이도, 완료 여부를 공유합니다. 먼저 서버에 저장된 추첨을 기준으로 삼고, 이후 기기에서 발견된 다른 추첨은 `mission_data.sync-conflicts.json`에 보관합니다.

서버를 실행하는 PowerShell에서 아래 명령을 사용합니다. 테스트용 코드와 SQLite 파일을 사용하며 OpenAI 키가 없어도 실행됩니다.

```powershell
$env:DAILY_MISSION_SYNC_CODES = python -c "import secrets; print(secrets.token_urlsafe(24))"
$env:DAILY_MISSION_SYNC_DB = Join-Path $env:TEMP "daily-mission-sync-preview.sqlite3"
$env:DAILY_MISSION_VERIFY_PORT = "8876"
$env:DAILY_MISSION_SYNC_CODES
python verification_server.py --sync-preview
```

앱을 실행하는 PowerShell에서 `$env:DAILY_MISSION_SYNC_URL = "http://127.0.0.1:8876/sync/v1"`을 설정하고 `python app.py`를 실행합니다. **설정 → 미션과 칭호 동기화**에서 위 코드를 입력합니다. 서로 다른 팀원을 시험하려면 서버의 `DAILY_MISSION_SYNC_CODES`에 테스트 코드를 두 개 쉼표로 구분해 넣습니다. 실제 데이터와 분리하려면 소스를 별도 테스트 폴더에 복사하고 그곳에서 실행하세요.

### 미션 관리 규칙

- 미션 내용은 공백을 정리한 뒤 1~120자로 제한됩니다.
- 난이도는 `쉬움`, `보통`, `어려움`만 사용할 수 있습니다.
- 내용이 같은 미션은 추가하거나 수정할 수 없습니다.
- 활성화된 미션만 새 추첨에 사용됩니다.
- 미션을 삭제해도 이미 저장된 추첨과 완료 기록은 유지됩니다.

실행 시 컴퓨터의 현지 날짜를 기준으로 그날 저장된 미션을 조회합니다. 아직 추첨하지 않은 종류를 선택해 난이도를 고르고, 같은 날 개인·팀 미션을 각각 하나씩 저장할 수 있습니다. 결과는 팀원의 `MissionStore`를 사용해 `mission_data.json`에 날짜와 미션 종류별로 저장합니다. 기존 날짜별 JSON 기록은 개인 미션으로 자동 변환되며, 첫 실행 때 기존 SQLite 기록도 한 번 가져옵니다. 이전 JSON에서 기본 목록에 없는 미션은 난이도 없이 표시합니다.

### 팀원 기능과 연결하기

- `missions.py`의 `Mission(id, content, difficulty)`는 기본 미션과 사용자 미션에 공통으로 사용할 수 있습니다. 난이도는 `DIFFICULTIES`에 있는 `쉬움`, `보통`, `어려움` 중 하나를 사용하세요. 사용자 미션에는 기본 미션과 겹치지 않는 고유 ID를 부여하세요.
- `mission_catalog.py`의 `list_catalog()`은 전체 미션 목록을 반환합니다.
- `mission_catalog.py`의 `active_missions(db_path=..., mission_type="personal")`은 지정 종류의 활성 미션만 추첨 역할에 제공합니다.
- `mission_catalog.py`의 `save_mission(content, difficulty, active=True, mission_id="", db_path=..., mission_type="personal")`은 미션을 추가하거나 수정합니다. `mission_id`가 없으면 추가이고, 있으면 수정입니다.
- `mission_catalog.py`의 `delete_mission(mission_id)`은 목록에서 미션을 삭제합니다. 기존 추첨과 완료 기록은 별도 저장소에 유지됩니다.
- `draw.py`의 `draw_mission(missions, difficulty)`에 기본 미션과 사용자 미션을 합친 목록을 넘길 수 있습니다. 선택한 난이도의 미션 한 개를 반환하며, 해당 난이도의 미션이 없으면 `ValueError`를 발생시킵니다.
- 완료 기록 기능은 `draw_storage.py`의 `load_draw(조회할_날짜, mission_type="personal")`로 해당 종류의 `DailyDraw`를 가져올 수 있습니다. 결과는 `date`와 `mission`을 가지며, 해당 날짜와 종류에 추첨 이력이 없으면 `None`을 반환합니다. 완료 기록을 추첨 결과와 연결할 때는 `date`, `mission_type`, `mission.id`를 사용하세요. 추첨 당시의 내용과 난이도는 저장된 결과에서도 읽을 수 있습니다.

### 역할별 제공 데이터

- 메인 화면 담당은 `active_missions()`으로 추첨 가능한 미션을 받고, 난이도와 미션 표시 화면을 구성합니다.
- 완료와 기록 담당은 `DailyDraw`의 `mission.id`와 날짜를 사용해 완료 상태와 이력을 저장합니다.
- 미션 목록 담당은 `Mission`, `CatalogEntry`, `list_catalog()`, `active_missions()`, `save_mission()`, `delete_mission()`을 유지합니다.
