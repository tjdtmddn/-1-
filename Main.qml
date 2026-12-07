import QtQuick
import QtQuick.Controls
import QtQuick.Layouts
import QtQuick.Window

ApplicationWindow {
    id: window
    required property QtObject controller
    readonly property color paper: mobile ? "#fffbff" : "#fcf4e9"
    readonly property color ink: "#3d1835"
    readonly property color plum: "#692d70"
    readonly property color muted: "#765d70"
    readonly property color lilac: mobile ? "#f0e0f8" : "#f1def3"
    readonly property color card: mobile ? "#faf3fb" : "#fff9f0"
    readonly property color edge: mobile ? "#ddd0df" : "#c4a995"
    readonly property color leaf: "#aaba7c"
    readonly property color green: "#dce5ba"
    readonly property color rose: "#af5264"
    readonly property bool mobile: controller.mobile
    readonly property bool useRail: mobile && screenLayout.width >= 600 && screenLayout.height >= 480
    readonly property int railWidth: useRail ? 88 : 0
    readonly property real bodyWidth: Math.max(0, screenLayout.width - railWidth)
    readonly property real bodyGutter: mobile ? Math.max(bodyWidth < 360 ? 12 : 16, (bodyWidth - 680) / 2) : 21
    readonly property var visibleMissions: controller.adminUnlocked ? controller.catalog : controller.catalog.filter(mission => mission.active)
    readonly property string uiFont: mobile ? "sans-serif" : "Malgun Gothic"
    property string selectedDifficulty: ""
    property string calendarSelection: ""
    property bool showUpdateBanner: false
    property bool yearlyHistory: false
    property string catalogScopeFilter: "all"
    readonly property var visibleCatalog: catalogScopeFilter === "all"
        ? visibleMissions : visibleMissions.filter(entry => entry.missionType === catalogScopeFilter)
    readonly property var visibleHistoryRecords: yearlyHistory ? controller.yearRecords : controller.monthRecords
    readonly property string drawDifficulty: controller.availableDifficulties.includes(selectedDifficulty)
        ? selectedDifficulty : (controller.availableDifficulties[0] || "")

    width: mobile ? Screen.width : 490
    height: mobile ? Screen.height : 602
    minimumWidth: mobile ? 0 : 390
    minimumHeight: mobile ? 0 : 480
    visible: true
    title: "하루 랜덤 미션"
    color: paper
    font.family: uiFont

    component InkText: Text {
        color: window.ink
        font.family: window.uiFont
        font.pixelSize: 14
        verticalAlignment: Text.AlignVCenter
    }

    component PaperButton: Button {
        id: button
        property color fill: window.plum
        property color textColor: "white"
        implicitHeight: window.mobile ? 48 : 45
        padding: 9
        font.family: window.uiFont
        font.pixelSize: 15
        font.bold: true
        hoverEnabled: true
        contentItem: InkText {
            text: button.text
            font: button.font
            color: button.enabled ? button.textColor : window.muted
            horizontalAlignment: Text.AlignHCenter
        }
        background: Rectangle {
            radius: window.mobile ? height / 2 : 9
            color: button.enabled ? button.down ? Qt.darker(button.fill, 1.14)
                : button.hovered ? Qt.darker(button.fill, 1.06) : button.fill : window.green
            border.color: button.visualFocus ? window.ink : "transparent"
            border.width: 2
        }
    }

    component PaperHeading: Item {
        id: heading
        property string title
        implicitWidth: caption.implicitWidth + (window.mobile ? 0 : 86)
        implicitHeight: window.mobile ? 35 : 39
        Doodle {
            anchors.fill: parent
            visible: !window.mobile
            kind: "heading"
        }
        InkText {
            id: caption
            anchors.centerIn: parent
            text: heading.title
            font.pixelSize: 21
            font.bold: true
        }
    }

    component PageScroll: ScrollView {
        contentWidth: availableWidth
        clip: true
        ScrollBar.horizontal.policy: ScrollBar.AlwaysOff
    }

    Dialog {
        id: pinDialog
        objectName: "adminPinDialog"
        parent: Overlay.overlay
        anchors.centerIn: parent
        width: Math.min(405, window.width - 38)
        modal: true
        title: "관리자 인증"

        function openForEditing() {
            pinField.text = ""
            pinError.text = ""
            open()
            pinField.forceActiveFocus()
        }

        background: Rectangle { color: window.card; radius: 12; border.color: window.edge }
        contentItem: ColumnLayout {
            spacing: 9
            InkText { text: "미션을 추가·수정·삭제하려면 PIN을 입력하세요."; wrapMode: Text.Wrap }
            TextField {
                id: pinField
                objectName: "adminPinField"
                Layout.fillWidth: true
                echoMode: TextInput.Password
                inputMethodHints: Qt.ImhDigitsOnly
                maximumLength: 8
                selectByMouse: true
                Accessible.name: "관리자 PIN"
                onAccepted: confirmPinButton.clicked()
            }
            InkText {
                id: pinError
                visible: text.length > 0
                Layout.fillWidth: true
                color: window.rose
                wrapMode: Text.Wrap
                text: ""
            }
            RowLayout {
                Layout.alignment: Qt.AlignRight
                PaperButton { text: "취소"; fill: window.lilac; textColor: window.ink; onClicked: pinDialog.close() }
                PaperButton {
                    id: confirmPinButton
                    objectName: "confirmAdminPinButton"
                    text: "확인"
                    enabled: pinField.text.length > 0
                    onClicked: {
                        if (controller.verifyAdminPin(pinField.text)) {
                            pinDialog.close()

                        } else {
                            pinError.text = controller.pinLocked
                                ? "PIN 입력 횟수를 초과했습니다. 앱을 다시 시작해 주세요."
                                : "PIN이 올바르지 않습니다."
                            pinField.selectAll()
                            pinField.forceActiveFocus()
                        }
                    }
                }
            }
        }
    }

    Dialog {
        id: titleDialog
        objectName: "titleDialog"
        parent: Overlay.overlay
        anchors.centerIn: parent
        width: Math.min(405, window.width - 38)
        modal: true
        title: "칭호 선택"

        background: Rectangle { color: window.card; radius: 12; border.color: window.edge }
        contentItem: ColumnLayout {
            spacing: 8
            InkText {
                Layout.fillWidth: true
                text: "획득한 칭호를 선택하거나 자동 선택으로 돌아갈 수 있어요."
                wrapMode: Text.Wrap
                color: window.muted
            }
            ScrollView {
                Layout.fillWidth: true
                Layout.preferredHeight: Math.min(titleOptionList.implicitHeight, window.height * 0.52)
                contentWidth: availableWidth
                clip: true
                ColumnLayout {
                    id: titleOptionList
                    width: parent.width
                    spacing: 5
                    Repeater {
                        model: controller.titleOptions
                        delegate: PaperButton {
                            required property var modelData
                            objectName: "title-option-" + (modelData.id || "automatic")
                            Layout.fillWidth: true
                            implicitHeight: 56
                            padding: 6
                            fill: controller.selectedTitleId === modelData.id
                                ? window.plum : window.lilac
                            textColor: controller.selectedTitleId === modelData.id
                                ? "white" : window.ink
                            contentItem: ColumnLayout {
                                spacing: 1
                                InkText {
                                    Layout.fillWidth: true
                                    text: modelData.name
                                    font.pixelSize: 12
                                    font.bold: true
                                    color: controller.selectedTitleId === modelData.id
                                        ? "white" : window.ink
                                    horizontalAlignment: Text.AlignHCenter
                                }
                                InkText {
                                    Layout.fillWidth: true
                                    text: modelData.description
                                        ? modelData.description + " · " + modelData.earnedOn
                                        : "가장 최근 획득한 칭호를 자동으로 표시합니다."
                                    font.pixelSize: 10
                                    color: controller.selectedTitleId === modelData.id
                                        ? "white" : window.muted
                                    horizontalAlignment: Text.AlignHCenter
                                    wrapMode: Text.Wrap
                                }
                            }
                            onClicked: {
                                controller.setSelectedTitle(modelData.id)
                                titleDialog.close()
                            }
                        }
                    }
                }
            }
            PaperButton {
                Layout.alignment: Qt.AlignRight
                text: "닫기"
                fill: window.lilac
                textColor: window.ink
                onClicked: titleDialog.close()
            }
        }
    }

    Dialog {
        id: missionEditor
        objectName: "missionEditor"
        parent: Overlay.overlay
        anchors.centerIn: parent
        width: Math.min(405, window.width - 38)
        modal: true
        title: missionId ? "미션 수정" : "미션 추가"
        property string missionId: ""

        function openFor(entry) {
            missionId = entry ? entry.missionId : ""
            contentField.text = entry ? entry.content : ""
            difficultyField.currentIndex = entry ? controller.difficulties.indexOf(entry.difficulty) : 0
            const missionType = entry ? entry.missionType
                : window.catalogScopeFilter === "all" ? "personal" : window.catalogScopeFilter
            missionTypeField.currentIndex = controller.missionTypes.findIndex(
                item => item.key === missionType
            )
            activeField.checked = entry ? entry.active : true
            editError.text = ""
            open()
        }

        onOpened: contentField.forceActiveFocus()
        background: Rectangle { color: window.card; radius: 12; border.color: window.edge }
        contentItem: ColumnLayout {
            spacing: 9
            InkText { text: "미션 내용"; font.bold: true }
            TextField {
                id: contentField
                objectName: "missionContentField"
                Layout.fillWidth: true
                placeholderText: "예: 10분 산책하기"
                maximumLength: 120
                selectByMouse: true
                Accessible.name: "미션 내용"
            }
            InkText { text: "난이도"; font.bold: true }
            ComboBox {
                id: difficultyField
                objectName: "missionDifficultyField"
                Layout.fillWidth: true
                model: controller.difficulties
                Accessible.name: "난이도"
            }
            InkText { text: "종류"; font.bold: true }
            ComboBox {
                id: missionTypeField
                objectName: "missionTypeField"
                Layout.fillWidth: true
                model: controller.missionTypes
                textRole: "label"
                valueRole: "key"
                Accessible.name: "미션 종류"
            }
            Switch {
                id: activeField
                objectName: "missionActiveSwitch"
                visible: missionEditor.missionId.length > 0
                text: checked ? "활성화" : "비활성화"
                Accessible.name: "미션 활성화"
            }
            InkText {
                id: editError
                visible: text.length > 0
                Layout.fillWidth: true
                color: window.rose
                wrapMode: Text.Wrap
            }
            RowLayout {
                Layout.alignment: Qt.AlignRight
                PaperButton { text: "취소"; fill: window.lilac; textColor: window.ink; onClicked: missionEditor.close() }
                PaperButton {
                    objectName: "saveMissionButton"
                    text: "저장"
                    enabled: contentField.text.trim().length > 0
                    onClicked: {
                        editError.text = controller.saveMission(
                            missionEditor.missionId,
                            contentField.text,
                            difficultyField.currentText,
                            activeField.checked,
                            missionTypeField.currentValue
                        )
                        if (!editError.text)
                            missionEditor.close()
                    }
                }
            }
        }
    }

    Dialog {
        id: deleteDialog
        objectName: "deleteMissionDialog"
        parent: Overlay.overlay
        anchors.centerIn: parent
        width: Math.min(405, window.width - 38)
        modal: true
        title: "미션 삭제"
        property string missionId: ""
        property string missionContent: ""

        function openFor(entry) {
            missionId = entry.missionId
            missionContent = entry.content
            deleteError.text = ""
            open()
        }

        background: Rectangle { color: window.card; radius: 12; border.color: window.edge }
        contentItem: ColumnLayout {
            spacing: 11
            InkText {
                Layout.fillWidth: true
                text: "‘" + deleteDialog.missionContent + "’ 미션을 삭제할까요?"
                wrapMode: Text.Wrap
                font.bold: true
            }
            InkText {
                Layout.fillWidth: true
                text: "이미 저장된 추첨과 완료 기록은 유지됩니다."
                wrapMode: Text.Wrap
                color: window.muted
            }
            InkText {
                id: deleteError
                visible: text.length > 0
                Layout.fillWidth: true
                wrapMode: Text.Wrap
                color: window.rose
            }
            RowLayout {
                Layout.alignment: Qt.AlignRight
                PaperButton { text: "취소"; fill: window.lilac; textColor: window.ink; onClicked: deleteDialog.close() }
                PaperButton {
                    objectName: "confirmDeleteButton"
                    text: "삭제"
                    fill: window.rose
                    onClicked: {
                        deleteError.text = controller.deleteMission(deleteDialog.missionId)
                        if (!deleteError.text)
                            deleteDialog.close()
                    }
                }
            }
        }
    }

    Dialog {
        id: animationSettings
        objectName: "animationSettings"
        parent: Overlay.overlay
        anchors.centerIn: parent
        width: Math.min(360, window.width - 38)
        modal: true
        title: "설정"
        background: Rectangle { color: window.card; radius: 12; border.color: window.edge }
        contentItem: ColumnLayout {
            spacing: 8
            ButtonGroup { id: animationOptions }
            Repeater {
                model: [
                    { mode: "dice", label: "주사위 굴리기" },
                    { mode: "ball", label: "공 뽑기" },
                    { mode: "scratch", label: "복권 긁기" }
                ]
                delegate: RadioButton {
                    required property var modelData
                    objectName: "animation-" + modelData.mode
                    ButtonGroup.group: animationOptions
                    Layout.fillWidth: true
                    text: modelData.label
                    checked: controller.animationMode === modelData.mode
                    onClicked: controller.setAnimationMode(modelData.mode)
                }
            }
            ColumnLayout {
                visible: controller.updater.enabled
                Layout.fillWidth: true
                spacing: 6
                InkText {
                    Layout.fillWidth: true
                    text: "앱 버전 " + controller.updater.currentVersion
                    font.bold: true
                }
                InkText {
                    objectName: "updateStatus"
                    visible: text.length > 0
                    Layout.fillWidth: true
                    wrapMode: Text.Wrap
                    color: window.muted
                    text: controller.updater.message
                }
                ProgressBar {
                    Layout.fillWidth: true
                    visible: controller.updater.state === "downloading"
                    to: 100
                    value: controller.updater.progress
                }
                Flow {
                    Layout.fillWidth: true
                    Layout.preferredHeight: childrenRect.height
                    spacing: 6
                    PaperButton {
                        objectName: "checkAndroidUpdate"
                        text: "업데이트 확인"
                        fill: window.lilac
                        textColor: window.ink
                        enabled: !controller.updater.busy
                        onClicked: controller.updater.check()
                    }
                    PaperButton {
                        objectName: "downloadAndroidUpdate"
                        visible: !!controller.updater.availableVersion && !controller.updater.busy
                        text: controller.updater.state === "ready" ? "설치 화면 열기" : "업데이트"
                        onClicked: controller.updater.update()
                    }
                }
            }
            PaperButton {
                objectName: "openHistorySync"
                visible: controller.historySync.available
                Layout.fillWidth: true
                text: "Wi-Fi 동기화"
                fill: window.lilac
                textColor: window.ink
                onClicked: {
                    animationSettings.close()
                    historySyncDialog.open()
                }
            }
            PaperButton {
                objectName: "closeAnimationSettings"
                Layout.alignment: Qt.AlignRight
                text: "닫기"
                onClicked: animationSettings.close()
            }
        }
    }

    Dialog {
        id: historySyncDialog
        objectName: "historySyncDialog"
        parent: Overlay.overlay
        anchors.centerIn: parent
        width: Math.min(405, window.width - 28)
        modal: true
        title: "Wi-Fi 동기화"
        onClosed: historySyncCode.clear()
        background: Rectangle { color: window.card; radius: 12; border.color: window.edge }

        contentItem: ColumnLayout {
            spacing: 8
            InkText {
                Layout.fillWidth: true
                wrapMode: Text.Wrap
                text: "두 기기를 같은 Wi-Fi에 연결하세요. 한쪽에서 공유를 열고 다른 쪽에 연결 정보를 입력하세요."
            }
            PaperButton {
                objectName: "openLanHost"
                visible: !controller.historySync.pairingInfo
                Layout.fillWidth: true
                text: "이 기기에서 공유 열기"
                enabled: !controller.historySync.busy
                onClicked: controller.historySync.startHosting()
            }
            TextField {
                objectName: "lanPairingInfo"
                visible: !!controller.historySync.pairingInfo
                Layout.fillWidth: true
                readOnly: true
                selectByMouse: true
                text: controller.historySync.pairingInfo
                Accessible.name: "Wi-Fi 연결 정보"
            }
            PaperButton {
                objectName: "copyLanPairing"
                visible: !!controller.historySync.pairingInfo
                Layout.fillWidth: true
                text: "내 기기용 연결 정보 복사"
                fill: window.lilac
                textColor: window.ink
                onClicked: controller.historySync.copyPairing()
            }
            PaperButton {
                visible: !!controller.historySync.pairingInfo
                Layout.fillWidth: true
                text: "팀원용 연결 정보 생성 및 복사"
                fill: window.lilac
                textColor: window.ink
                onClicked: controller.historySync.copyMemberPairing()
            }
            TextField {
                id: historySyncCode
                objectName: "historySyncCode"
                visible: !controller.historySync.pairingInfo
                enabled: !controller.historySync.busy
                Layout.fillWidth: true
                echoMode: TextInput.Password
                inputMethodHints: Qt.ImhNoPredictiveText | Qt.ImhNoAutoUppercase
                placeholderText: "다른 기기에서 복사한 Wi-Fi 연결 정보"
                Accessible.name: "다른 기기에서 복사한 Wi-Fi 연결 정보"
            }
            InkText {
                objectName: "historySyncStatus"
                Layout.fillWidth: true
                visible: text.length > 0
                wrapMode: Text.Wrap
                text: controller.historySync.message
            }
            PaperButton {
                objectName: "startHistorySync"
                Layout.fillWidth: true
                text: historySyncCode.text.trim().length > 0 ? "연결 및 동기화" : "지금 동기화"
                enabled: !controller.historySync.busy
                    && (controller.historySync.connected || historySyncCode.text.trim().length > 0)
                onClicked: {
                    if (historySyncCode.text.trim().length > 0) {
                        controller.historySync.connectCode(historySyncCode.text)
                        historySyncCode.clear()
                    } else {
                        controller.historySync.syncNow()
                    }
                }
            }
            PaperButton {
                visible: !!controller.historySync.pairingInfo || controller.historySync.connected || controller.historySync.busy
                Layout.fillWidth: true
                text: controller.historySync.pairingInfo ? "이 기기의 공유 닫기" : "연결 해제"
                fill: window.lilac
                textColor: window.ink
                onClicked: {
                    if (controller.historySync.pairingInfo)
                        controller.historySync.stopHosting()
                    else
                        controller.historySync.disconnectPeer()
                }
            }
        }
    }

    Connections {
        target: controller
        function onChanged() {
            if (drawMotion && drawMotion.active && !controller.daily.missionId)
                drawMotion.finish()
        }
    }

    PhotoProof {
        id: photoProof
        parent: Overlay.overlay
        anchors.centerIn: parent
        width: Math.min(405, window.width - 28)
        controller: window.controller
        cardColor: window.card
        borderColor: window.edge
        ink: window.ink
    }

    Dialog {
        id: rerollDialog
        objectName: "rerollDialog"
        parent: Overlay.overlay
        anchors.centerIn: parent
        width: Math.min(360, window.width - 38)
        modal: true
        title: "오늘의 미션 다시 뽑기"
        onOpened: rerollDifficulty.currentIndex = Math.max(0,
            controller.availableDifficulties.indexOf(controller.daily.difficulty))

        background: Rectangle { color: window.card; radius: 12; border.color: window.edge }
        contentItem: ColumnLayout {
            ComboBox {
                id: rerollDifficulty
                Layout.fillWidth: true
                model: controller.availableDifficulties
                Accessible.name: "다시 뽑을 난이도"
            }
            InkText {
                Layout.fillWidth: true
                text: controller.error
                visible: text.length > 0
                wrapMode: Text.Wrap
                color: window.rose
            }
            RowLayout {
                Layout.alignment: Qt.AlignRight
                PaperButton {
                    text: "취소"
                    fill: window.lilac
                    textColor: window.ink
                    onClicked: rerollDialog.close()
                }
                PaperButton {
                    text: "다시 뽑기"
                    enabled: !!rerollDifficulty.currentText && !controller.photoVerifier.busy
                    onClicked: {
                        if (controller.rerollToday(rerollDifficulty.currentText)) {
                            rerollDialog.close()
                            drawMotion.start(controller.animationMode)
                        }
                    }
                }
            }
        }
    }

    Dialog {
        id: titleManagementDialog
        objectName: "titleManagementDialog"
        parent: Overlay.overlay
        anchors.centerIn: parent
        width: Math.min(430, window.width - 30)
        modal: true
        title: "칭호 관리"
        background: Rectangle { color: window.card; radius: 12; border.color: window.edge }
        contentItem: ColumnLayout {
            spacing: 8
            InkText {
                Layout.fillWidth: true
                text: "칭호 조건을 바꾸면 기존 기록에도 다시 적용됩니다."
                wrapMode: Text.Wrap
                color: window.muted
            }
            PaperButton {
                objectName: "addTitleButton"
                Layout.alignment: Qt.AlignRight
                implicitHeight: 36
                text: "칭호 추가"
                onClicked: titleEditor.openFor(null)
            }
            InkText {
                visible: controller.titleCatalog.length === 0
                Layout.alignment: Qt.AlignHCenter
                text: "등록된 칭호가 없어요."
                color: window.muted
            }
            ScrollView {
                Layout.fillWidth: true
                Layout.preferredHeight: Math.min(titleManagementList.implicitHeight, window.height * 0.52)
                contentWidth: availableWidth
                clip: true
                ColumnLayout {
                    id: titleManagementList
                    width: parent.width
                    spacing: 6
                    Repeater {
                        model: controller.titleCatalog
                        delegate: Rectangle {
                            id: titleEntry
                            required property var modelData
                            Layout.fillWidth: true
                            implicitHeight: titleEntryRow.implicitHeight + 12
                            color: window.card
                            border.color: window.edge
                            radius: 8
                            RowLayout {
                                id: titleEntryRow
                                width: parent.width - 12
                                anchors.centerIn: parent
                                spacing: 5
                                ColumnLayout {
                                    Layout.fillWidth: true
                                    spacing: 2
                                    InkText {
                                        Layout.fillWidth: true
                                        text: titleEntry.modelData.name
                                        font.bold: true
                                        wrapMode: Text.Wrap
                                    }
                                    InkText {
                                        Layout.fillWidth: true
                                        text: titleEntry.modelData.description
                                        color: window.muted
                                        font.pixelSize: 10
                                        wrapMode: Text.Wrap
                                    }
                                    InkText {
                                        text: titleEntry.modelData.metricLabel + " · " + titleEntry.modelData.threshold
                                            + (titleEntry.modelData.metric === "streak" ? "일" : "회")
                                        color: window.plum
                                        font.pixelSize: 10
                                    }
                                }
                                PaperButton {
                                    objectName: "edit-title-" + titleEntry.modelData.id
                                    implicitHeight: 34
                                    padding: 6
                                    font.pixelSize: 11
                                    text: "수정"
                                    fill: window.lilac
                                    textColor: window.ink
                                    onClicked: titleEditor.openFor(titleEntry.modelData)
                                }
                                PaperButton {
                                    objectName: "delete-title-" + titleEntry.modelData.id
                                    implicitHeight: 34
                                    padding: 6
                                    font.pixelSize: 11
                                    text: "삭제"
                                    fill: window.lilac
                                    textColor: window.rose
                                    onClicked: titleDeleteDialog.openFor(titleEntry.modelData)
                                }
                            }
                        }
                    }
                }
            }
            PaperButton {
                Layout.alignment: Qt.AlignRight
                text: "닫기"
                fill: window.lilac
                textColor: window.ink
                onClicked: titleManagementDialog.close()
            }
        }
    }

    Connections {
        target: controller.updater
        function onUpdateAvailable() { window.showUpdateBanner = true }
    }

    Timer {
        interval: 900
        running: controller.updater.enabled
        repeat: false
        onTriggered: controller.updater.check()
    }

    Timer {
        interval: 15000
        repeat: true
        running: true
        onTriggered: controller.checkDate()
    }

    ColumnLayout {
        id: screenLayout
        anchors.fill: parent
        spacing: 0

        Rectangle {
            id: mobileAppBar
            objectName: "mobileAppBar"
            visible: window.mobile
            Layout.fillWidth: true
            Layout.preferredHeight: 64
            color: window.paper

            RowLayout {
                anchors.fill: parent
                anchors.leftMargin: 16
                anchors.rightMargin: 12
                spacing: 10

                Doodle {
                    Layout.preferredWidth: 44
                    Layout.preferredHeight: 46
                    Layout.alignment: Qt.AlignVCenter
                    kind: "dice"
                }
                ColumnLayout {
                    Layout.fillWidth: true
                    Layout.minimumWidth: 0
                    spacing: 1

                    InkText {
                        Layout.fillWidth: true
                        text: window.title
                        font.pixelSize: window.bodyWidth < 340 ? 18 : 21
                        font.bold: true
                        elide: Text.ElideRight
                    }
                    InkText {
                        Layout.fillWidth: true
                        text: controller.today
                        color: window.muted
                        font.pixelSize: 12
                    }
                }
                PaperButton {
                    objectName: "mobileSettingsButton"
                    Layout.minimumWidth: 52
                    text: "설정"
                    fill: "transparent"
                    textColor: window.plum
                    onClicked: animationSettings.open()
                }
            }

            Rectangle {
                anchors.bottom: parent.bottom
                width: parent.width
                height: 1
                color: window.edge
            }
        }

        Item {
            visible: !window.mobile
            Layout.fillWidth: true
            Layout.preferredHeight: 120

            PaperButton {
                objectName: "animationSettingsButton"
                anchors.top: parent.top
                anchors.right: parent.right
                anchors.topMargin: 8
                anchors.rightMargin: 10
                text: "설정"
                fill: window.lilac
                textColor: window.ink
                padding: 5
                implicitHeight: 30
                font.pixelSize: 12
                onClicked: animationSettings.open()
            }

            Row {
                id: brand
                anchors.horizontalCenter: parent.horizontalCenter
                anchors.top: parent.top
                anchors.topMargin: 17
                spacing: 6
                InkText {
                    text: "하루 랜덤 미션"
                    height: 49
                    font.pixelSize: window.mobile && window.width < 380 ? 24 : 31
                    font.bold: true
                    font.letterSpacing: -0.6
                    Doodle {
                        width: 148
                        height: 9
                        anchors.top: parent.bottom
                        kind: "underline"
                    }
                }
                Doodle { width: 55; height: 53; kind: "dice" }
            }

            Item {
                width: 146
                height: 29
                anchors.horizontalCenter: parent.horizontalCenter
                anchors.bottom: parent.bottom
                anchors.bottomMargin: 11
                Doodle { anchors.fill: parent; kind: "tape" }
                InkText {
                    anchors.centerIn: parent
                    text: controller.today
                    font.pixelSize: 13
                    font.bold: true
                }
            }

            Doodle {
                anchors.left: parent.left
                anchors.right: parent.right
                anchors.bottom: parent.bottom
                height: 7
                kind: "seam"
            }
        }

        TabBar {
            id: tabs
            objectName: "mainTabs"
            visible: !window.mobile
            Layout.fillWidth: true
            Layout.leftMargin: 21
            Layout.rightMargin: 21
            Layout.topMargin: 8
            spacing: 5
            background: Item {}
            onCurrentIndexChanged: controller.refresh()

            Repeater {
                model: ["오늘의 미션", "미션 목록", "기록", "팀"]
                delegate: TabButton {
                    id: tab
                    required property string modelData
                    required property int index
                    objectName: ["todayTab", "catalogTab", "historyTab", "teamTab"][index]
                    text: modelData
                    implicitHeight: 39
                    font.pixelSize: 14
                    font.bold: true
                    contentItem: InkText {
                        text: tab.text
                        font: tab.font
                        color: tab.checked ? "white" : window.ink
                        horizontalAlignment: Text.AlignHCenter
                    }
                    background: Rectangle {
                        radius: 7
                        color: tab.checked ? window.plum : window.lilac
                        border.color: tab.visualFocus ? window.ink : "transparent"
                        border.width: 2
                    }
                }
            }
        }

        RowLayout {
            visible: controller.error.length > 0
            Layout.fillWidth: true
            Layout.margins: 13
            Layout.leftMargin: 13 + window.railWidth
            InkText {
                Layout.fillWidth: true
                text: controller.error
                wrapMode: Text.WordWrap
                color: window.rose
            }
            PaperButton { text: "다시 시도"; onClicked: controller.refresh() }
        }

        Rectangle {
            objectName: "androidUpdateBanner"
            visible: controller.updater.enabled && !!controller.updater.availableVersion
                && (window.showUpdateBanner || controller.updater.state === "downloading"
                    || controller.updater.state === "preparing" || controller.updater.state === "installing")
            Layout.fillWidth: true
            Layout.leftMargin: window.bodyGutter + window.railWidth
            Layout.rightMargin: window.bodyGutter
            Layout.topMargin: 8
            implicitHeight: updateBannerContent.implicitHeight + 16
            color: window.lilac
            radius: 12

            ColumnLayout {
                id: updateBannerContent
                width: parent.width - 20
                anchors.centerIn: parent
                spacing: 2
                InkText {
                    Layout.fillWidth: true
                    text: controller.updater.message
                    wrapMode: Text.Wrap
                    font.bold: true
                }
                ProgressBar {
                    Layout.fillWidth: true
                    visible: controller.updater.state === "downloading"
                    to: 100
                    value: controller.updater.progress
                }
                RowLayout {
                    Layout.alignment: Qt.AlignRight
                    visible: !controller.updater.busy
                    PaperButton {
                        text: "나중에"
                        fill: "transparent"
                        textColor: window.plum
                        onClicked: window.showUpdateBanner = false
                    }
                    PaperButton {
                        objectName: "bannerDownloadUpdate"
                        text: controller.updater.state === "ready" ? "설치 화면 열기" : "업데이트"
                        onClicked: controller.updater.update()
                    }
                }
            }
        }

        StackLayout {
            objectName: "missionPages"
            Layout.fillWidth: true
            Layout.fillHeight: true
            Layout.leftMargin: window.bodyGutter + window.railWidth
            Layout.rightMargin: window.bodyGutter
            Layout.topMargin: window.mobile ? 12 : 16
            Layout.bottomMargin: window.mobile ? 10 : 21
            currentIndex: tabs.currentIndex
            onCurrentIndexChanged: {
                if (currentIndex === 3)
                    controller.team.refresh()
            }

            PageScroll {
                objectName: "todayPage"
                ColumnLayout {
                    width: parent.width
                    spacing: 10

                    PaperHeading {
                        Layout.alignment: window.mobile ? Qt.AlignLeft : Qt.AlignHCenter
                        title: drawMotion.active ? "미션 추첨" : controller.daily.missionId
                            ? "오늘의 " + controller.daily.missionTypeLabel
                            : controller.missionTypeLabel + " 난이도 선택"
                    }

                    Rectangle {
                        objectName: "currentTitleCard"
                        Layout.fillWidth: true
                        implicitHeight: titleContent.implicitHeight + 16
                        radius: 10
                        color: window.card
                        border.color: window.edge
                        ColumnLayout {
                            id: titleContent
                            width: parent.width - 20
                            anchors.centerIn: parent
                            spacing: 4
                            InkText {
                                Layout.fillWidth: true
                                text: "현재 칭호"
                                color: window.muted
                                font.pixelSize: 11
                                horizontalAlignment: Text.AlignHCenter
                            }
                            InkText {
                                objectName: "currentTitleName"
                                Layout.fillWidth: true
                                text: controller.currentTitle.name
                                font.bold: true
                                horizontalAlignment: Text.AlignHCenter
                                wrapMode: Text.Wrap
                            }
                            InkText {
                                Layout.fillWidth: true
                                text: controller.currentTitle.description
                                color: window.muted
                                font.pixelSize: 11
                                horizontalAlignment: Text.AlignHCenter
                                wrapMode: Text.Wrap
                            }
                            PaperButton {
                                objectName: "openTitleCollection"
                                Layout.alignment: Qt.AlignHCenter
                                implicitHeight: 34
                                font.pixelSize: 12
                                text: "칭호 목록 · " + controller.earnedTitles.length + "개"
                                fill: window.lilac
                                textColor: window.ink
                                onClicked: titleDialog.open()
                            }
                        }
                    }

                    RowLayout {
                        Layout.fillWidth: true
                        Repeater {
                            model: controller.missionTypes
                            delegate: PaperButton {
                                required property var modelData
                                objectName: "mission-mode-" + modelData.key
                                Layout.fillWidth: true
                                implicitHeight: 38
                                text: modelData.label
                                fill: controller.missionType === modelData.key ? window.plum : window.lilac
                                textColor: controller.missionType === modelData.key ? "white" : window.ink
                                onClicked: {
                                    window.selectedDifficulty = ""
                                    controller.setMissionType(modelData.key)
                                }
                            }
                        }
                    }

                    ColumnLayout {
                        visible: !controller.daily.missionId && !drawMotion.active
                        Layout.fillWidth: true
                        spacing: 8
                        ButtonGroup { id: difficultyGroup }

                        Repeater {
                            model: controller.difficulties
                            delegate: RadioButton {
                                id: option
                                required property string modelData
                                required property int index
                                objectName: "difficulty" + index
                                ButtonGroup.group: difficultyGroup
                                Layout.fillWidth: true
                                text: modelData
                                enabled: controller.availableDifficulties.includes(modelData)
                                checked: window.drawDifficulty === modelData
                                onClicked: window.selectedDifficulty = modelData
                                implicitHeight: 52
                                leftPadding: 16
                                font.pixelSize: 17
                                font.bold: true
                                indicator: Rectangle {
                                    x: option.leftPadding
                                    y: (option.height - height) / 2
                                    width: 18
                                    height: width
                                    radius: width / 2
                                    color: "transparent"
                                    border.width: 1.7
                                    border.color: option.checked ? "#903fa3" : window.muted
                                    Rectangle {
                                        anchors.centerIn: parent
                                        width: 10
                                        height: width
                                        radius: width / 2
                                        color: "#903fa3"
                                        visible: option.checked
                                    }
                                }
                                contentItem: InkText {
                                    text: option.text
                                    font: option.font
                                    color: option.enabled ? window.ink : window.muted
                                    leftPadding: 31
                                }
                                background: Rectangle {
                                    radius: 8
                                    color: option.checked ? window.lilac : window.card
                                    border.color: option.checked || option.visualFocus ? "#9f55ac" : window.edge
                                    border.width: option.checked || option.visualFocus ? 1.5 : 1
                                }
                            }
                        }

                        PaperButton {
                            objectName: "drawButton"
                            Layout.fillWidth: true
                            Layout.topMargin: 6
                            implicitHeight: 51
                            font.pixelSize: 17
                            text: "오늘의 미션 뽑기"
                            enabled: window.drawDifficulty.length > 0
                            onClicked: {
                                if (controller.pick(window.drawDifficulty))
                                    drawMotion.start(controller.animationMode)
                            }
                        }
                        InkText {
                            Layout.fillWidth: true
                            visible: !window.drawDifficulty
                            text: "추첨할 수 있는 활성 미션이 없어요. 미션관리에서 추가하거나 활성화해 주세요."
                            wrapMode: Text.Wrap
                            color: window.muted
                        }
                    }

                    DrawAnimation {
                        id: drawMotion
                        Layout.fillWidth: true
                        missionContent: controller.daily.content || ""
                        ink: window.ink
                        plum: window.plum
                        muted: window.muted
                        lilac: window.lilac
                        card: window.card
                        edge: window.edge
                        uiFont: window.uiFont
                    }

                    ColumnLayout {
                        visible: !!controller.daily.missionId && !drawMotion.active
                        Layout.fillWidth: true
                        spacing: 9

                        Rectangle {
                            Layout.fillWidth: true
                            implicitHeight: result.implicitHeight + 32
                            radius: 12
                            color: window.card
                            border.color: window.edge
                            ColumnLayout {
                                id: result
                                width: parent.width - 28
                                anchors.centerIn: parent
                                spacing: 6

                                Doodle {
                                    Layout.alignment: Qt.AlignHCenter
                                    Layout.preferredWidth: 116
                                    Layout.preferredHeight: 101
                                    kind: controller.daily.missionId === "basic-01" ? "water" : "dice"
                                }
                                Rectangle {
                                    Layout.alignment: Qt.AlignHCenter
                                    visible: !!controller.daily.difficulty
                                    implicitWidth: difficultyText.implicitWidth + 27
                                    implicitHeight: 27
                                    radius: 7
                                    color: window.green
                                    InkText {
                                        id: difficultyText
                                        anchors.centerIn: parent
                                        text: controller.daily.difficulty || ""
                                        font.bold: true
                                    }
                                }
                                InkText {
                                    objectName: "missionText"
                                    Layout.fillWidth: true
                                    text: controller.daily.content || ""
                                    horizontalAlignment: Text.AlignHCenter
                                    wrapMode: Text.Wrap
                                    font.pixelSize: 25
                                    font.bold: true
                                }
                            }
                        }

                        PaperButton {
                            objectName: "completeButton"
                            Layout.alignment: Qt.AlignHCenter
                            text: controller.daily.completed ? "완료됨" : "인증샷 등록"
                            enabled: !controller.daily.completed
                            onClicked: photoProof.open()
                        }

                        PaperButton {
                            objectName: "rerollButton"
                            Layout.alignment: Qt.AlignHCenter
                            visible: controller.adminUnlocked && !controller.daily.completed
                            implicitHeight: 37
                            font.pixelSize: 13
                            text: "난이도 선택 후 다시 뽑기"
                            fill: window.lilac
                            textColor: window.ink
                            enabled: !controller.photoVerifier.busy
                            onClicked: rerollDialog.open()
                        }

                        InkText {
                            Layout.alignment: Qt.AlignHCenter
                            Layout.fillWidth: true
                            visible: controller.daily.completed || controller.photoStatus.length > 0
                            text: controller.daily.completed ? "완료 도장이 찍혔어요!" : controller.photoStatus
                            color: controller.photoVerifier.busy ? window.muted
                                : controller.daily.completed ? window.plum : window.rose
                            horizontalAlignment: Text.AlignHCenter
                            wrapMode: Text.Wrap
                        }
                    }
                }
            }

            PageScroll {
                objectName: "catalogPage"
                ColumnLayout {
                    width: parent.width
                    spacing: 9
                    PaperHeading {
                        Layout.alignment: window.mobile ? Qt.AlignLeft : Qt.AlignHCenter
                        title: "미션 목록"
                    }
                    Flow {
                        Layout.fillWidth: true
                        Layout.preferredHeight: childrenRect.height
                        spacing: 6
                        PaperButton {
                            objectName: "adminAccessButton"
                            text: controller.adminUnlocked ? "관리자 잠금" : "관리자 인증"
                            fill: window.lilac
                            textColor: window.ink
                            onClicked: {
                                if (controller.adminUnlocked)
                                    controller.lockAdmin()
                                else
                                    pinDialog.openForEditing()
                            }
                        }
                    }
                    InkText {
                        Layout.fillWidth: true
                        text: "개인 미션과 팀 미션을 나누어 확인하고 관리할 수 있어요."
                        color: window.muted
                        wrapMode: Text.Wrap
                    }
                    RowLayout {
                        Layout.fillWidth: true
                        Repeater {
                            model: [
                                { key: "all", label: "전체" },
                                { key: "personal", label: "개인" },
                                { key: "team", label: "팀" }
                            ]
                            delegate: PaperButton {
                                required property var modelData
                                objectName: "catalog-filter-" + modelData.key
                                Layout.fillWidth: true
                                implicitHeight: 36
                                font.pixelSize: 12
                                text: modelData.label
                                fill: window.catalogScopeFilter === modelData.key ? window.plum : window.lilac
                                textColor: window.catalogScopeFilter === modelData.key ? "white" : window.ink
                                onClicked: window.catalogScopeFilter = modelData.key
                            }
                        }
                    }
                    PaperButton {
                        objectName: "addMissionButton"
                        Layout.alignment: Qt.AlignRight
                        visible: controller.adminUnlocked
                        text: "미션 추가"
                        onClicked: missionEditor.openFor(null)
                    }
                    PaperButton {
                        objectName: "manageTitlesButton"
                        Layout.alignment: Qt.AlignRight
                        visible: controller.adminUnlocked
                        fill: window.lilac
                        textColor: window.ink
                        text: "칭호 관리"
                        onClicked: titleManagementDialog.open()
                    }
                    PaperButton {
                        objectName: "adminLoginButton"
                        Layout.alignment: Qt.AlignRight
                        visible: !controller.adminUnlocked
                        fill: window.lilac
                        textColor: window.ink
                        text: "관리자 인증"
                        onClicked: pinDialog.openForCatalog()
                    }
                    InkText {
                        visible: window.visibleCatalog.length === 0
                        Layout.alignment: Qt.AlignHCenter
                        text: "이 종류에 등록된 미션이 없어요."
                        color: window.muted
                    }
                    Repeater {
                        model: window.visibleCatalog
                        delegate: Rectangle {
                            id: entry
                            required property var modelData
                            Layout.fillWidth: true
                            implicitHeight: entryRow.implicitHeight + 18
                            color: window.card
                            border.color: window.edge
                            radius: 9

                            RowLayout {
                                id: entryRow
                                width: parent.width - 20
                                anchors.centerIn: parent
                                spacing: 6
                                ColumnLayout {
                                    Layout.fillWidth: true
                                    spacing: 3
                                    InkText {
                                        Layout.fillWidth: true
                                        text: entry.modelData.content
                                        wrapMode: Text.Wrap
                                        font.bold: true
                                    }
                                    InkText {
                                    text: entry.modelData.missionTypeLabel + " · "
                                            + entry.modelData.difficulty
                                            + (entry.modelData.active ? " · 활성" : " · 비활성")
                                        color: entry.modelData.active ? window.plum : window.muted
                                        font.pixelSize: 12
                                    }
                                }
                                PaperButton {
                                    objectName: "edit-" + entry.modelData.missionId
                                    visible: controller.adminUnlocked
                                    text: "수정"
                                    implicitHeight: 34
                                    fill: window.lilac
                                    textColor: window.ink
                                    onClicked: missionEditor.openFor(entry.modelData)
                                }
                                PaperButton {
                                    objectName: "delete-" + entry.modelData.missionId
                                    visible: controller.adminUnlocked
                                    text: "삭제"
                                    implicitHeight: 34
                                    fill: window.lilac
                                    textColor: window.rose
                                    onClicked: deleteDialog.openFor(entry.modelData)
                                }
                            }
                        }
                    }
                }
            }

            PageScroll {
                objectName: "historyPage"
                ColumnLayout {
                    width: parent.width
                    spacing: 10
                    PaperHeading {
                        Layout.alignment: window.mobile ? Qt.AlignLeft : Qt.AlignHCenter
                        title: "미션 기록"
                    }

                    RowLayout {
                        Layout.fillWidth: true
                        PaperButton {
                            objectName: "historyMonthMode"
                            Layout.fillWidth: true
                            text: "월별"
                            fill: window.yearlyHistory ? window.lilac : window.plum
                            textColor: window.yearlyHistory ? window.ink : "white"
                            onClicked: {
                                window.yearlyHistory = false
                                window.calendarSelection = ""
                                recordList.currentIndex = -1
                            }
                        }
                        PaperButton {
                            objectName: "historyYearMode"
                            Layout.fillWidth: true
                            text: "연도별"
                            fill: window.yearlyHistory ? window.plum : window.lilac
                            textColor: window.yearlyHistory ? "white" : window.ink
                            onClicked: {
                                window.yearlyHistory = true
                                window.calendarSelection = ""
                                recordList.currentIndex = -1
                            }
                        }
                    }

                    RowLayout {
                        visible: window.yearlyHistory
                        Layout.fillWidth: true
                        PaperButton {
                            objectName: "previousYear"
                            Layout.preferredWidth: 36
                            implicitHeight: 33
                            text: "‹"
                            fill: window.lilac
                            textColor: window.ink
                            Accessible.name: "이전 해"
                            onClicked: {
                                controller.changeYear(-1)
                                recordList.currentIndex = -1
                            }
                        }
                        InkText {
                            Layout.fillWidth: true
                            text: controller.yearTitle
                            font.bold: true
                            horizontalAlignment: Text.AlignHCenter
                        }
                        PaperButton {
                            objectName: "nextYear"
                            Layout.preferredWidth: 36
                            implicitHeight: 33
                            text: "›"
                            fill: window.lilac
                            textColor: window.ink
                            Accessible.name: "다음 해"
                            onClicked: {
                                controller.changeYear(1)
                                recordList.currentIndex = -1
                            }
                        }
                    }

                    Rectangle {
                        visible: !window.yearlyHistory
                        Layout.fillWidth: true
                        implicitHeight: monthSummaryText.implicitHeight + 16
                        color: window.card
                        border.color: window.edge
                        radius: 9
                        InkText {
                            id: monthSummaryText
                            anchors.centerIn: parent
                            text: controller.monthTitle + "  ·  총 " + controller.monthSummary.total
                                + "건  ·  완료 " + controller.monthSummary.completed
                                + "건  ·  완료율 " + controller.monthSummary.completionRate + "%"
                            font.pixelSize: 12
                            font.bold: true
                        }
                    }

                    Rectangle {
                        visible: window.yearlyHistory
                        Layout.fillWidth: true
                        implicitHeight: yearSummaryText.implicitHeight + 16
                        color: window.card
                        border.color: window.edge
                        radius: 9
                        InkText {
                            id: yearSummaryText
                            anchors.centerIn: parent
                            text: controller.yearTitle + "  ·  총 " + controller.yearSummary.total
                                + "건  ·  완료 " + controller.yearSummary.completed
                                + "건  ·  완료율 " + controller.yearSummary.completionRate + "%"
                            font.pixelSize: 12
                            font.bold: true
                        }
                    }

                    Rectangle {
                        visible: window.yearlyHistory
                        Layout.fillWidth: true
                        implicitHeight: yearMonthList.implicitHeight + 12
                        color: window.card
                        border.color: window.edge
                        radius: 9
                        ColumnLayout {
                            id: yearMonthList
                            width: parent.width - 16
                            anchors.centerIn: parent
                            spacing: 3
                            Repeater {
                                model: controller.yearMonths
                                delegate: PaperButton {
                                    required property var modelData
                                    objectName: "history-month-summary-" + modelData.month
                                    Layout.fillWidth: true
                                    implicitHeight: 30
                                    padding: 4
                                    font.pixelSize: 11
                                    text: modelData.month + "월  ·  총 " + modelData.total
                                        + "건  ·  완료 " + modelData.completed
                                        + "건  ·  완료율 " + modelData.completionRate + "%"
                                    fill: window.lilac
                                    textColor: window.ink
                                    onClicked: {
                                        controller.selectMonth(modelData.month)
                                        window.yearlyHistory = false
                                        window.calendarSelection = ""
                                        recordList.currentIndex = -1
                                    }
                                }
                            }
                        }
                    }

                    Rectangle {
                        objectName: "historyCalendar"
                        visible: !window.yearlyHistory
                        Layout.fillWidth: true
                        implicitHeight: calendarBody.implicitHeight + 18
                        color: window.card
                        border.color: window.edge
                        radius: 10

                        ColumnLayout {
                            id: calendarBody
                            width: parent.width - 22
                            anchors.centerIn: parent
                            spacing: 4
                            RowLayout {
                                Layout.fillWidth: true
                                PaperButton {
                                    objectName: "previousMonth"
                                    Layout.preferredWidth: window.mobile ? 48 : 36
                                    implicitHeight: window.mobile ? 48 : 33
                                    text: "‹"
                                    fill: window.lilac
                                    textColor: window.ink
                                    Accessible.name: "이전 달"
                                    onClicked: {
                                        controller.changeMonth(-1)
                                        window.calendarSelection = ""
                                        recordList.currentIndex = -1
                                    }
                                }
                                InkText {
                                    Layout.fillWidth: true
                                    text: controller.monthTitle
                                    font.bold: true
                                    horizontalAlignment: Text.AlignHCenter
                                }
                                PaperButton {
                                    objectName: "nextMonth"
                                    Layout.preferredWidth: window.mobile ? 48 : 36
                                    implicitHeight: window.mobile ? 48 : 33
                                    text: "›"
                                    fill: window.lilac
                                    textColor: window.ink
                                    Accessible.name: "다음 달"
                                    onClicked: {
                                        controller.changeMonth(1)
                                        window.calendarSelection = ""
                                        recordList.currentIndex = -1
                                    }
                                }
                            }
                            GridLayout {
                                Layout.fillWidth: true
                                columns: 7
                                columnSpacing: 3
                                rowSpacing: 2
                                Repeater {
                                    model: "월화수목금토일".split("")
                                    delegate: InkText {
                                        required property string modelData
                                        Layout.fillWidth: true
                                        Layout.preferredWidth: 1
                                        text: modelData
                                        color: window.muted
                                        font.pixelSize: 11
                                        horizontalAlignment: Text.AlignHCenter
                                    }
                                }
                                Repeater {
                                    model: controller.calendarDays
                                    delegate: Button {
                                        id: dayCell
                                        required property var modelData
                                        Layout.fillWidth: true
                                        Layout.preferredWidth: 1
                                        Layout.preferredHeight: window.mobile ? 42 : 24
                                        objectName: "history-day-" + modelData.date
                                        enabled: !!modelData.date
                                        padding: 0
                                        Accessible.name: modelData.date
                                        onClicked: {
                                            window.calendarSelection = modelData.date
                                            const index = controller.monthRecords.findIndex(record => record.date === modelData.date)
                                            recordList.currentIndex = index
                                            if (index >= 0)
                                                recordList.positionViewAtIndex(index, ListView.Contain)
                                        }
                                        background: Rectangle {
                                            radius: 4
                                            color: dayCell.modelData.today || (dayCell.enabled
                                                && window.calendarSelection === dayCell.modelData.date) ? window.lilac : "transparent"
                                            border.color: dayCell.visualFocus ? window.plum : "transparent"
                                        }

                                        contentItem: InkText {
                                            horizontalAlignment: Text.AlignHCenter
                                            text: dayCell.modelData.number
                                                ? dayCell.modelData.number + (dayCell.modelData.completed ? " ✓" : "") : ""
                                            font.pixelSize: 12
                                            font.bold: dayCell.modelData.today || dayCell.modelData.completed
                                            color: dayCell.modelData.completed ? window.rose : window.ink
                                        }
                                    }
                                }
                            }
                        }
                    }

                    InkText {
                        Layout.alignment: Qt.AlignHCenter
                        visible: window.visibleHistoryRecords.length === 0 && !window.calendarSelection
                        text: "선택한 기간에 기록이 없어요."
                        color: window.muted
                    }

                    GridLayout {
                        id: historyGrid
                        visible: window.visibleHistoryRecords.length > 0 || !!window.calendarSelection
                        Layout.fillWidth: true
                        columns: window.mobile && width < 410 ? 1 : 2
                        rowSpacing: 9
                        columnSpacing: 9
                        ListView {
                            id: recordList
                            objectName: "recordList"
                            visible: window.visibleHistoryRecords.length > 0
                            Layout.fillWidth: historyGrid.columns === 1
                            Layout.preferredWidth: 166
                            Layout.preferredHeight: window.mobile ? Math.min(142, count * 49 - 3) : 108
                            clip: true
                            spacing: 3
                            model: window.visibleHistoryRecords
                            delegate: PaperButton {
                                required property var modelData
                                required property int index
                                width: ListView.view.width
                                implicitHeight: window.mobile ? 46 : 32
                                font.pixelSize: window.mobile ? 13 : 11
                                text: modelData.date + " · " + modelData.missionTypeLabel
                                      + (modelData.completed ? " ✓" : "")
                                fill: recordList.currentIndex === index ? window.plum : window.lilac
                                textColor: recordList.currentIndex === index ? "white" : window.ink
                                onClicked: {
                                    window.calendarSelection = ""
                                    recordList.currentIndex = index
                                }
                            }
                            ScrollBar.vertical: ScrollBar {}
                        }
                        Rectangle {
                            id: recordDetail
                            readonly property var entry: recordList.currentIndex >= 0
                                ? window.visibleHistoryRecords[recordList.currentIndex]
                                : window.calendarSelection ? null : window.visibleHistoryRecords[0]
                            Layout.fillWidth: true
                            Layout.minimumHeight: Math.max(108, recordCopy.implicitHeight + 24)
                            radius: window.mobile ? 16 : 9
                            color: window.card
                            border.color: window.edge
                            ColumnLayout {
                                id: recordCopy
                                width: parent.width - 20
                                anchors.centerIn: parent
                                spacing: 4
                                InkText {
                                    Layout.alignment: Qt.AlignHCenter
                                    text: recordDetail.entry ? recordDetail.entry.date : window.calendarSelection
                                    color: window.muted
                                    font.pixelSize: 12
                                }
                                InkText {
                                    objectName: "historyDetail"
                                    Layout.fillWidth: true
                                    text: recordDetail.entry ? recordDetail.entry.content : "이 날짜에는 저장된 미션이 없습니다."
                                    wrapMode: Text.Wrap
                                    horizontalAlignment: Text.AlignHCenter
                                    font.bold: true
                                }
                                InkText {
                                    Layout.alignment: Qt.AlignHCenter
                                    text: recordDetail.entry
                                        ? recordDetail.entry.missionTypeLabel + " · "
                                          + (recordDetail.entry.difficulty ? recordDetail.entry.difficulty + " · " : "")
                                          + (recordDetail.entry.completed ? "완료" : "진행 중") : ""
                                    color: window.plum
                                    font.pixelSize: 12
                                }
                                Image {
                                    objectName: "recordProofImage"
                                    Layout.fillWidth: true
                                    Layout.preferredHeight: visible ? 145 : 0
                                    visible: status === Image.Ready
                                    source: recordDetail.entry && recordDetail.entry.completed
                                        ? controller.proofImage(recordDetail.entry.date, recordDetail.entry.missionType) : ""
                                    sourceSize: Qt.size(500, 500)
                                    fillMode: Image.PreserveAspectFit
                                    asynchronous: true
                                }
                            }
                        }
                    }
                }
            }
            PageScroll {
                id: teamPage
                objectName: "teamPage"
                readonly property QtObject team: controller.team
                readonly property var teamState: team.state
                Timer {
                    interval: 20000
                    repeat: true
                    running: tabs.currentIndex === 3 && teamPage.team.online
                    onTriggered: teamPage.team.refresh()
                }
                Connections {
                    target: teamPage.team
                    function onOperationCompleted(action) {
                        if (action === "create")
                            teamName.clear()
                        else if (action === "join")
                            inviteInput.clear()
                    }
                }
                ColumnLayout {
                    width: parent.width
                    spacing: 9

                    PaperHeading {
                        Layout.alignment: window.mobile ? Qt.AlignLeft : Qt.AlignHCenter
                        title: "팀 미션"
                    }
                    RowLayout {
                        Layout.fillWidth: true
                        PaperButton {
                            Layout.fillWidth: true
                            text: teamPage.team.cloudMode ? "✓ 인터넷 팀" : "인터넷 팀"
                            enabled: !teamPage.team.busy
                            onClicked: teamPage.team.setCloudMode(true)
                        }
                        PaperButton {
                            Layout.fillWidth: true
                            text: !teamPage.team.cloudMode ? "✓ Wi-Fi/기기 팀" : "Wi-Fi/기기 팀"
                            enabled: !teamPage.team.busy
                            onClicked: teamPage.team.setCloudMode(false)
                        }
                    }
                    InkText {
                        Layout.fillWidth: true
                        wrapMode: Text.Wrap
                        color: window.muted
                        text: teamPage.team.cloudMode
                            ? "인터넷 팀은 여러 기기에서 동기화됩니다. 이전한 기존 팀은 새 초대 코드를 공유하세요."
                            : teamPage.team.online
                                ? "같은 Wi-Fi 동기화 공유 기기의 팀과 연결되어 있습니다."
                                : "기기 안에 저장되는 팀입니다. 같은 Wi-Fi 팀은 설정에서 동기화를 연결하세요."
                    }
                    TextField {
                        id: memberName
                        objectName: "teamMemberName"
                        visible: teamPage.team.online
                        enabled: !teamPage.team.busy
                        Layout.fillWidth: true
                        placeholderText: "팀에서 사용할 이름"
                        maximumLength: 24
                        Accessible.name: placeholderText
                    }
                    RowLayout {
                        Layout.fillWidth: true
                        TextField {
                            id: teamName
                            objectName: "teamName"
                            Layout.fillWidth: true
                            placeholderText: "팀 이름"
                            maximumLength: 40
                            enabled: !teamPage.team.busy
                            Accessible.name: placeholderText
                            onAccepted: if (createTeam.enabled) createTeam.clicked()
                        }
                        PaperButton {
                            id: createTeam
                            objectName: "createTeam"
                            text: "만들기"
                            enabled: !teamPage.team.busy && !!teamName.text.trim()
                                && (!teamPage.team.online || !!memberName.text.trim())
                            onClicked: {
                                if (teamPage.team.create(teamName.text, memberName.text) && !teamPage.team.online)
                                    teamName.clear()
                            }
                        }
                    }
                    RowLayout {
                        Layout.fillWidth: true
                        TextField {
                            id: inviteInput
                            objectName: "teamInvite"
                            Layout.fillWidth: true
                            placeholderText: "초대 코드"
                            maximumLength: 32
                            enabled: !teamPage.team.busy
                            Accessible.name: placeholderText
                            onAccepted: if (joinTeam.enabled) joinTeam.clicked()
                        }
                        PaperButton {
                            id: joinTeam
                            objectName: "joinTeam"
                            text: "합류"
                            enabled: !teamPage.team.busy && !!inviteInput.text.trim()
                                && (!teamPage.team.online || !!memberName.text.trim())
                            onClicked: {
                                if (teamPage.team.join(inviteInput.text, memberName.text) && !teamPage.team.online)
                                    inviteInput.clear()
                            }
                        }
                    }
                    InkText {
                        Layout.fillWidth: true
                        visible: teamPage.team.busy
                        text: "팀 정보를 동기화하고 있어요."
                        color: window.muted
                    }
                    InkText {
                        Layout.fillWidth: true
                        visible: !!text
                        wrapMode: Text.Wrap
                        text: teamPage.team.error
                        color: window.rose
                    }
                    ComboBox {
                        id: teamPicker
                        objectName: "teamPicker"
                        Layout.fillWidth: true
                        visible: count > 0
                        enabled: !teamPage.team.busy
                        model: teamPage.teamState.teams || []
                        textRole: "name"
                        valueRole: "teamId"
                        currentIndex: model.findIndex(team => team.teamId === teamPage.teamState.selected)
                        Accessible.name: "팀 선택"
                        onActivated: teamPage.team.select(currentValue)
                    }
                    ColumnLayout {
                        Layout.fillWidth: true
                        visible: !!teamPage.teamState.selected
                        spacing: 8
                        RowLayout {
                            Layout.fillWidth: true
                            InkText {
                                Layout.fillWidth: true
                                wrapMode: Text.Wrap
                                text: teamPage.teamState.inviteCode
                                    ? "초대 코드 " + teamPage.teamState.inviteCode + " · " + teamPage.teamState.memberCount + "명" : ""
                            }
                            PaperButton {
                                text: "코드 복사"
                                onClicked: teamPage.team.copyInvite()
                            }
                        }
                        InkText {
                            Layout.fillWidth: true
                            wrapMode: Text.Wrap
                            font.bold: true
                            text: teamPage.teamState.mission || "추첨할 수 있는 활성 팀 미션이 없어요."
                        }
                        PaperButton {
                            objectName: "completeTeam"
                            Layout.fillWidth: true
                            text: teamPage.teamState.completed ? "완료했어요" : "팀 미션 완료"
                            enabled: !teamPage.team.busy && !!teamPage.teamState.mission && !teamPage.teamState.completed
                            onClicked: teamPage.team.complete()
                        }
                        Repeater {
                            model: teamPage.teamState.memberStatuses || []
                            delegate: InkText {
                                required property var modelData
                                Layout.fillWidth: true
                                wrapMode: Text.Wrap
                                textFormat: Text.PlainText
                                color: modelData.completed ? window.plum : window.muted
                                text: modelData.name + (modelData.self ? " (나)" : "") + " · "
                                    + (modelData.completed ? "완료" : "진행 중")
                            }
                        }
                        RowLayout {
                            Layout.fillWidth: true
                            PaperButton {
                                text: "‹"
                                enabled: !teamPage.team.busy
                                Accessible.name: "팀 기록 이전 달"
                                onClicked: teamPage.team.changeMonth(-1)
                            }
                            InkText {
                                Layout.fillWidth: true
                                horizontalAlignment: Text.AlignHCenter
                                text: teamPage.teamState.monthTitle || ""
                            }
                            PaperButton {
                                text: "›"
                                enabled: !teamPage.team.busy
                                Accessible.name: "팀 기록 다음 달"
                                onClicked: teamPage.team.changeMonth(1)
                            }
                        }
                        InkText {
                            Layout.fillWidth: true
                            text: "완료 " + (teamPage.teamState.completedCount || 0) + " / 전체 " + teamRecords.count
                        }
                        Repeater {
                            id: teamRecords
                            model: teamPage.teamState.monthly || []
                            delegate: InkText {
                                required property var modelData
                                Layout.fillWidth: true
                                wrapMode: Text.Wrap
                                textFormat: Text.PlainText
                                text: modelData.date + " · " + (modelData.completed ? "완료" : "진행 중")
                                    + "\n" + modelData.mission
                            }
                        }
                    }
                }
            }
        }

        MobileNavigation {
            objectName: "mobileNavigationBar"
            visible: window.mobile && !window.useRail
            Layout.fillWidth: true
            selected: tabs.currentIndex
            color: window.card
            textColor: window.plum
            muted: window.muted
            indicator: window.lilac
            divider: window.edge
            onNavigationRequested: index => tabs.currentIndex = index
        }
    }

    MobileNavigation {
        objectName: "mobileNavigationRail"
        visible: window.useRail
        rail: true
        anchors.left: parent.left
        anchors.top: parent.top
        anchors.topMargin: mobileAppBar.height
        anchors.bottom: parent.bottom
        selected: tabs.currentIndex
        color: window.card
        textColor: window.plum
        muted: window.muted
        indicator: window.lilac
        divider: window.edge
        onNavigationRequested: index => tabs.currentIndex = index
    }
}
