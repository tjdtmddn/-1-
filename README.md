# -1-

## 하루 랜덤 미션 생성기

Windows에서 `하루 랜덤 미션.exe`를 더블클릭하면 앱이 열립니다. 실행 파일과 `runtime` 폴더는 같은 위치에 두세요. 기록과 미션 목록을 옮길 때는 `mission_data.json`과 `daily_missions.sqlite3`도 함께 복사합니다.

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
- 처음 실행할 때 닉네임을 설정하며, 이후 **설정**에서 변경할 수 있습니다. 닉네임은 기기에 저장되고 현재 칭호 위에 표시됩니다.
- 화면 상단 **설정**에서 닉네임과 표시할 칭호를 바꾸고, 주사위 굴리기·공 뽑기·복권 긁기 중 추첨 모션을 선택할 수 있습니다. 기본은 주사위 굴리기이며 설정은 재실행 후에도 유지됩니다. 복권은 드래그해서 긁을 수 있고, 모든 모션에서 **결과 바로 보기**를 사용할 수 있습니다.
- **미션 목록**은 인증 없이 볼 수 있습니다. 미션 추가·수정·삭제와 활성화 변경은 관리자 PIN 입력 후에만 할 수 있습니다. 기본 PIN은 `1234`이며, 배포 환경에서는 아래 환경 변수로 변경할 수 있습니다.
- 미션을 추가·수정·삭제할 수 있습니다. 수정 화면에서 활성화 여부를 바꿀 수 있습니다. 활성화된 미션만 새 추첨에 사용되며, 기존 추첨과 완료 기록은 유지됩니다.
- **기록**에서 월별 완료 수와 날짜별 미션을 볼 수 있습니다.
- **팀**에서 팀을 생성하고 초대 코드를 복사하거나 입력할 수 있습니다. 팀별 오늘의 미션을 완료하고 월별 기록을 조회할 수 있습니다. 팀 데이터는 기기의 `team_mission_data.json`에 저장되며, 초대 코드는 같은 저장 파일에 있는 팀에 합류할 때 사용됩니다.

```powershell
$env:DAILY_MISSION_ADMIN_PIN = "본인_4~8자리_PIN"
python app.py
```

PIN은 공백 없이 숫자 4~8자리여야 합니다. 유효하지 않은 값은 기본 PIN으로 대체됩니다. PIN은 계속 틀리면 현재 앱 세션에서 추가 시도가 차단되며, 앱을 다시 시작하면 인증을 다시 확인합니다.

### 온라인 AI 사진 인증

1. 서버에서 `OPENAI_API_KEY`와 `DAILY_MISSION_VERIFY_TOKEN`을 설정한 뒤 `python verification_server.py`를 실행합니다. OpenAI 키는 서버에 보관합니다.
2. 데스크톱 테스트에서는 앱을 시작하기 전에 `DAILY_MISSION_VERIFY_URL=http://127.0.0.1:8765/verify`와 접속 코드를 `DAILY_MISSION_VERIFY_TOKEN`으로 설정합니다. 안드로이드 배포에서는 서버를 HTTPS로 제공하고, 빌드 환경의 `DAILY_MISSION_VERIFY_URL`에 공개 HTTPS 주소를 설정합니다. APK에는 주소만 포함됩니다.
3. **오늘의 미션 → 카메라로 인증**을 누르면 카메라가 열립니다. 처음에는 카메라 권한을 허용해야 합니다. 비공개 서버에서 접속 코드가 필요한 경우에만 입력 화면이 표시됩니다.
4. **촬영하고 인증**을 누르면 촬영한 사진이 온라인 AI로 자동 전송됩니다. 판정이 명확한 **완료**일 때만 오늘 미션이 완료 처리됩니다. 불확실하거나 오류가 나면 다시 촬영할 수 있습니다.

서버의 `DAILY_MISSION_VERIFY_PUBLIC_LIMIT`를 양의 정수로 설정하면 코드 없는 요청에도 온라인 AI 판정을 제공합니다. 기본값은 `0`입니다. 한도는 모든 코드 없는 요청이 공유하며, 서버 실행 중 최근 24시간의 판정 호출을 셉니다. 서버가 재시작되면 집계는 초기화됩니다. OpenAI API 키와 팀 접속 코드는 서버에 보관합니다.

### 안드로이드 개발용 APK

안드로이드 화면에서는 개인 미션과 팀 미션을 별도로 추첨·기록하고, 미션 목록을 PIN 없이 열어 볼 수 있습니다. 처음 실행할 때 닉네임을 설정하며, 설정에서 닉네임과 표시할 칭호를 변경할 수 있습니다. 기본 칭호 50개를 제공하며, 기록은 월별 또는 연도별로 확인할 수 있습니다. 관리자 PIN 인증 후 미션과 칭호를 추가·수정·삭제하고, 개인 미션을 난이도를 골라 다시 추첨할 수 있습니다. 완료 기록에 따라 칭호를 획득하고 표시할 칭호를 선택할 수 있습니다. 휴대폰의 좁은 화면에서는 하단 탭을 표시하고, 충분히 넓고 높은 화면에서는 왼쪽 탐색 메뉴로 전환합니다. 추첨과 완료 기록은 기기 안의 앱 전용 저장 공간에 저장됩니다.

실제 APK 빌드는 Linux 또는 macOS에서 진행합니다. Windows에서는 WSL에 Linux 배포판을 설치한 환경을 사용할 수 있습니다. Linux의 가상 환경에 `PySide6==6.12.0`을 설치하고, [Qt 안드로이드 배포 문서](https://doc.qt.io/qtforpython-6/deployment/deployment-pyside6-android-deploy.html)에 맞는 JDK, SDK, NDK와 같은 버전의 Android용 PySide6 및 Shiboken6 휠을 준비합니다. 아래는 ARM64 휴대폰용 예시입니다.

```bash
python -m pip install "PySide6==6.12.0"
python android/build_apk.py \
  --wheel-pyside /path/to/pyside6-6.12.0-6.12.0-cp310-abi3-android_aarch64.whl \
  --wheel-shiboken /path/to/shiboken6-6.12.0-6.12.0-cp310-abi3-android_aarch64.whl \
  --sdk-path /path/to/android-sdk \
  --ndk-path /path/to/android-ndk
```

빌드가 완료되면 `dist/daily-mission-android.apk`가 생성됩니다. 이 파일은 기기 테스트용 디버그 APK입니다. 배포 소스에는 팀원의 예시 기록, 로컬 미션 데이터베이스, Windows 실행 파일이 포함되지 않습니다. 빌드 없이 배포할 소스만 확인하려면 `python android/build_apk.py --prepare-only 새_폴더`를 실행합니다.

### 안드로이드 업데이트 배포

앱을 열면 최신 Android 배포를 비동기로 확인합니다. **설정 → 업데이트 확인**에서도 다시 확인할 수 있습니다. 새 버전이 있으면 **APK 받기**가 브라우저에서 배포 파일을 열고, 설치는 휴대폰의 Android 화면에서 승인합니다.

1. `app_version.py`에서 `APP_VERSION`과 `ANDROID_VERSION_CODE`를 모두 올립니다. 후자는 이전 APK보다 큰 정수여야 합니다.
2. `codex/android-release-0.1.10` 브랜치의 Actions 빌드는 검증용 unsigned APK를 artifact로 올립니다. 공개 배포는 기존 설치본과 같은 서명 키가 필요합니다.
3. GitHub Environment `Daily Mission Android Release`의 secrets에 `ANDROID_KEYSTORE_BASE64`, `ANDROID_KEY_ALIAS`, `ANDROID_KEYSTORE_PASSWORD`, `ANDROID_KEY_PASSWORD`, `ANDROID_SIGNING_CERT_SHA256`를 안전하게 등록한 뒤 `android-v`로 시작하는 버전 태그(예: `android-v0.1.10`)를 푸시합니다. 마지막 값은 기존 공개 APK의 인증서 SHA-256 지문이며, 새 서명이 일치하지 않으면 배포를 중단합니다. 태그 빌드는 APK를 서명·검증하고 GitHub Release의 `daily-mission-android.apk`로 게시합니다. 서명 키 파일을 저장소에 커밋하지 마세요.

### 미션 관리 규칙

- 미션 내용은 공백을 정리한 뒤 1~120자로 제한됩니다.
- 난이도는 `쉬움`, `보통`, `어려움`만 사용할 수 있습니다.
- 내용이 같은 미션은 추가하거나 수정할 수 없습니다.
- 활성화된 미션만 새 추첨에 사용됩니다.
- 미션을 삭제해도 이미 저장된 추첨과 완료 기록은 유지됩니다.

실행 시 컴퓨터의 현지 날짜를 기준으로 그날 저장된 미션을 조회합니다. 처음 실행한 날에는 난이도를 선택하고, 같은 날 다시 실행하면 기존 결과가 표시됩니다. 결과는 팀원의 `MissionStore`를 사용해 `mission_data.json`에 날짜별로 저장합니다. 첫 실행 때 기존 SQLite 기록을 한 번 가져옵니다. 같은 날짜에 다른 미션이 있으면 JSON 기록을 사용하며, 미션 내용이 같으면 완료 상태를 합칩니다. 이전 JSON에서 기본 목록에 없는 미션은 난이도 없이 표시합니다.

### 팀원 기능과 연결하기

- `missions.py`의 `Mission(id, content, difficulty)`는 기본 미션과 사용자 미션에 공통으로 사용할 수 있습니다. 난이도는 `DIFFICULTIES`에 있는 `쉬움`, `보통`, `어려움` 중 하나를 사용하세요. 사용자 미션에는 기본 미션과 겹치지 않는 고유 ID를 부여하세요.
- `mission_catalog.py`의 `list_catalog()`은 전체 미션 목록을 반환합니다.
- `mission_catalog.py`의 `active_missions(db_path=..., mission_type="personal")`은 종류별 활성 미션만 반환합니다. 팀 미션에는 `mission_type="team"`을 사용하세요.
- `mission_catalog.py`의 `save_mission(content, difficulty, active=True, mission_id="", db_path=..., mission_type="personal")`은 미션을 추가하거나 수정합니다. `mission_id`가 없으면 추가이고, 있으면 수정입니다.
- `mission_catalog.py`의 `delete_mission(mission_id)`은 목록에서 미션을 삭제합니다. 기존 추첨과 완료 기록은 별도 저장소에 유지됩니다.
- `draw.py`의 `draw_mission(missions, difficulty)`에 기본 미션과 사용자 미션을 합친 목록을 넘길 수 있습니다. 선택한 난이도의 미션 한 개를 반환하며, 해당 난이도의 미션이 없으면 `ValueError`를 발생시킵니다.
- 완료 기록 기능은 `draw_storage.py`의 `load_draw(조회할_날짜)`로 `DailyDraw`를 가져올 수 있습니다. 결과는 `date`와 `mission`을 가지며, 해당 날짜에 추첨 이력이 없으면 `None`을 반환합니다. 완료 기록을 추첨 결과와 연결할 때는 `date`와 `mission.id`를 사용하세요. 추첨 당시의 내용과 난이도는 저장된 결과에서도 읽을 수 있습니다.

### 역할별 제공 데이터

- 메인 화면 담당은 `active_missions()`으로 추첨 가능한 미션을 받고, 난이도와 미션 표시 화면을 구성합니다.
- 완료와 기록 담당은 `DailyDraw`의 `mission.id`와 날짜를 사용해 완료 상태와 이력을 저장합니다.
- 미션 목록 담당은 `Mission`, `CatalogEntry`, `list_catalog()`, `active_missions()`, `save_mission()`, `delete_mission()`을 유지합니다.
