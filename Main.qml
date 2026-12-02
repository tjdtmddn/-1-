import QtQuick
import QtQuick.Controls
import QtQuick.Dialogs
import QtQuick.Layouts
import QtMultimedia

ApplicationWindow {
    id: window
    readonly property color paper: "#fcf4e9"
    readonly property color ink: "#3d1835"
    readonly property color plum: "#692d70"
    readonly property color muted: "#765d70"
    readonly property color lilac: "#f1def3"
    readonly property color card: "#fff9f0"
    readonly property color edge: "#c4a995"
    readonly property color leaf: "#aaba7c"
    readonly property color green: "#dce5ba"
    readonly property color rose: "#af5264"
    readonly property string uiFont: "Malgun Gothic"
    property string selectedDifficulty: ""
    property string calendarSelection: ""
    property bool yearlyHistory: false
    property string catalogScopeFilter: "all"
    readonly property var visibleCatalog: catalogScopeFilter === "all"
        ? controller.catalog
        : controller.catalog.filter(entry => entry.missionType === catalogScopeFilter)
    readonly property var visibleHistoryRecords: yearlyHistory ? controller.yearRecords : controller.monthRecords
    readonly property string drawDifficulty: controller.availableDifficulties.includes(selectedDifficulty)
        ? selectedDifficulty : (controller.availableDifficulties[0] || "")

    width: 490
    height: 602
    minimumWidth: 390
    minimumHeight: 480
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
        implicitHeight: 45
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
            radius: 9
            color: button.enabled ? button.down ? Qt.darker(button.fill, 1.14)
                : button.hovered ? Qt.darker(button.fill, 1.06) : button.fill : window.green
            border.color: button.visualFocus ? window.ink : "transparent"
            border.width: 2
        }
    }

    component PaperHeading: Item {
        id: heading
        property string title
        implicitWidth: caption.implicitWidth + 86
        implicitHeight: 39
        Doodle {
            anchors.fill: parent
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

        function openForCatalog() {
            pinField.text = ""
            pinError.text = ""
            open()
            pinField.forceActiveFocus()
        }

        background: Rectangle { color: window.card; radius: 12; border.color: window.edge }
        contentItem: ColumnLayout {
            spacing: 9
            InkText { text: "미션관리를 위해 PIN을 입력하세요."; wrapMode: Text.Wrap }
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
                            tabs.currentIndex = 1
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
        id: proofDialog
        objectName: "proofDialog"
        parent: Overlay.overlay
        anchors.centerIn: parent
        width: Math.min(405, window.width - 38)
        modal: true
        title: "사진으로 미션 인증"
        onOpened: proofCamera.start()
        onClosed: proofCamera.stop()

        background: Rectangle { color: window.card; radius: 12; border.color: window.edge }
        contentItem: ColumnLayout {
            spacing: 9
            InkText {
                Layout.fillWidth: true
                text: "사진은 OpenAI로 전송되어 미션 수행 증거를 판별합니다. 사진만으로 완료 여부를 확인하기 어려우면 완료되지 않습니다."
                wrapMode: Text.Wrap
                color: window.muted
            }
            VideoOutput {
                id: cameraPreview
                Layout.fillWidth: true
                Layout.preferredHeight: 190
                fillMode: VideoOutput.PreserveAspectFit
            }
            InkText {
                id: cameraError
                Layout.fillWidth: true
                visible: text.length > 0
                text: ""
                wrapMode: Text.Wrap
                color: window.rose
            }
            RowLayout {
                Layout.fillWidth: true
                PaperButton {
                    Layout.fillWidth: true
                    text: "카메라 촬영"
                    enabled: proofImageCapture.readyForCapture && !controller.verifying
                    onClicked: proofImageCapture.captureToFile(controller.newCapturePath())
                }
                PaperButton {
                    Layout.fillWidth: true
                    fill: window.lilac
                    textColor: window.ink
                    text: "이미지 선택"
                    enabled: !controller.verifying
                    onClicked: {
                        proofDialog.close()
                        proofFileDialog.open()
                    }
                }
            }
            PaperButton {
                Layout.alignment: Qt.AlignRight
                fill: window.lilac
                textColor: window.ink
                text: "취소"
                onClicked: proofDialog.close()
            }
        }

        CaptureSession {
            camera: Camera {
                id: proofCamera
                onErrorOccurred: function(error, errorString) {
                    cameraError.text = errorString
                }
            }
            imageCapture: ImageCapture {
                id: proofImageCapture
                onImageSaved: function(id, fileName) {
                    proofDialog.close()
                    controller.verifyCapturedImage(fileName)
                }
                onErrorOccurred: function(id, error, errorString) {
                    cameraError.text = errorString
                }
            }
            videoOutput: cameraPreview
        }
    }

    FileDialog {
        id: proofFileDialog
        objectName: "proofFileDialog"
        title: "인증할 이미지 선택"
        fileMode: FileDialog.OpenFile
        nameFilters: ["Images (*.jpg *.jpeg *.png *.webp)"]
        onAccepted: controller.verifyImage(selectedFile.toString())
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
                                        text: titleEntry.modelData.metricLabel + " · "
                                            + titleEntry.modelData.threshold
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

    Dialog {
        id: titleEditor
        objectName: "titleEditor"
        parent: Overlay.overlay
        anchors.centerIn: parent
        width: Math.min(405, window.width - 38)
        modal: true
        title: titleId ? "칭호 수정" : "칭호 추가"
        property string titleId: ""

        function openFor(entry) {
            titleId = entry ? entry.id : ""
            titleName.text = entry ? entry.name : ""
            titleDescription.text = entry ? entry.description : ""
            titleMetric.currentIndex = entry
                ? controller.titleMetrics.findIndex(item => item.key === entry.metric) : 0
            titleThreshold.value = entry ? entry.threshold : 1
            titleError.text = ""
            open()
        }

        background: Rectangle { color: window.card; radius: 12; border.color: window.edge }
        contentItem: ColumnLayout {
            spacing: 8
            InkText { text: "이름"; font.bold: true }
            TextField {
                id: titleName
                objectName: "titleNameField"
                Layout.fillWidth: true
                maximumLength: 40
                placeholderText: "예: 꾸준한 실천가"
            }
            InkText { text: "설명"; font.bold: true }
            TextField {
                id: titleDescription
                objectName: "titleDescriptionField"
                Layout.fillWidth: true
                maximumLength: 120
                placeholderText: "예: 미션 10회 완료"
            }
            InkText { text: "획득 조건"; font.bold: true }
            ComboBox {
                id: titleMetric
                objectName: "titleMetricField"
                Layout.fillWidth: true
                model: controller.titleMetrics
                textRole: "label"
                valueRole: "key"
            }
            InkText { text: "기준 횟수"; font.bold: true }
            SpinBox {
                id: titleThreshold
                objectName: "titleThresholdField"
                Layout.fillWidth: true
                from: 1
                to: titleMetric.currentValue === "monthly" ? 31 : 100000
                value: 1
                editable: true
            }
            InkText {
                id: titleError
                visible: text.length > 0
                Layout.fillWidth: true
                color: window.rose
                wrapMode: Text.Wrap
            }
            RowLayout {
                Layout.fillWidth: true
                PaperButton {
                    visible: titleEditor.titleId.length > 0
                    text: "삭제"
                    fill: window.lilac
                    textColor: window.rose
                    onClicked: {
                        const entry = controller.titleCatalog.find(item => item.id === titleEditor.titleId)
                        if (entry) {
                            titleEditor.close()
                            titleDeleteDialog.openFor(entry)
                        }
                    }
                }
                Item { Layout.fillWidth: true }
                PaperButton {
                    text: "취소"
                    fill: window.lilac
                    textColor: window.ink
                    onClicked: titleEditor.close()
                }
                PaperButton {
                    objectName: "saveTitleButton"
                    text: "저장"
                    enabled: titleName.text.trim().length > 0
                    onClicked: {
                        titleError.text = controller.saveTitle(
                            titleEditor.titleId,
                            titleName.text,
                            titleDescription.text,
                            titleMetric.currentValue,
                            titleThreshold.value
                        )
                        if (!titleError.text)
                            titleEditor.close()
                    }
                }
            }
        }
    }

    Dialog {
        id: titleDeleteDialog
        objectName: "titleDeleteDialog"
        parent: Overlay.overlay
        anchors.centerIn: parent
        width: Math.min(405, window.width - 38)
        modal: true
        title: "칭호 삭제"
        property string titleId: ""
        property string titleName: ""

        function openFor(entry) {
            titleId = entry.id
            titleName = entry.name
            titleDeleteError.text = ""
            open()
        }

        background: Rectangle { color: window.card; radius: 12; border.color: window.edge }
        contentItem: ColumnLayout {
            spacing: 9
            InkText {
                Layout.fillWidth: true
                text: "‘" + titleDeleteDialog.titleName + "’ 칭호를 삭제할까요?"
                wrapMode: Text.Wrap
                font.bold: true
            }
            InkText {
                Layout.fillWidth: true
                text: "기존 기록으로 획득 여부를 다시 계산하며, 삭제한 칭호는 획득 목록에서 제거됩니다."
                wrapMode: Text.Wrap
                color: window.muted
            }
            InkText {
                id: titleDeleteError
                visible: text.length > 0
                Layout.fillWidth: true
                color: window.rose
                wrapMode: Text.Wrap
            }
            RowLayout {
                Layout.alignment: Qt.AlignRight
                PaperButton {
                    text: "취소"
                    fill: window.lilac
                    textColor: window.ink
                    onClicked: titleDeleteDialog.close()
                }
                PaperButton {
                    objectName: "confirmDeleteTitleButton"
                    text: "삭제"
                    fill: window.rose
                    onClicked: {
                        titleDeleteError.text = controller.deleteTitle(titleDeleteDialog.titleId)
                        if (!titleDeleteError.text)
                            titleDeleteDialog.close()
                    }
                }
            }
        }
    }

    Dialog {
        id: rerollDialog
        objectName: "rerollDialog"
        parent: Overlay.overlay
        anchors.centerIn: parent
        width: Math.min(405, window.width - 38)
        modal: true
        title: "재추첨 난이도 선택"
        onOpened: {
            const currentIndex = controller.availableDifficulties.indexOf(controller.daily.difficulty)
            rerollDifficulty.currentIndex = currentIndex >= 0 ? currentIndex : 0
        }

        background: Rectangle { color: window.card; radius: 12; border.color: window.edge }
        contentItem: ColumnLayout {
            spacing: 9
            InkText {
                Layout.fillWidth: true
                text: "현재 미션과 다른 난이도도 선택할 수 있습니다."
                wrapMode: Text.Wrap
                color: window.muted
            }
            ComboBox {
                id: rerollDifficulty
                objectName: "rerollDifficultyField"
                Layout.fillWidth: true
                model: controller.availableDifficulties
                Accessible.name: "재추첨 난이도"
            }
            InkText {
                Layout.fillWidth: true
                text: controller.daily.completed
                    ? "재추첨하면 오늘 기록이 교체되고 완료 상태가 초기화됩니다."
                    : "재추첨하면 오늘 기록의 미션이 교체됩니다."
                wrapMode: Text.Wrap
                color: window.muted
                font.pixelSize: 11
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
                    objectName: "confirmRerollButton"
                    text: "재추첨"
                    enabled: rerollDifficulty.currentIndex >= 0 && !controller.verifying
                    onClicked: {
                        controller.rerollToday(rerollDifficulty.currentText)
                        rerollDialog.close()
                    }
                }
            }
        }
    }

    Timer {
        interval: 15000
        repeat: true
        running: true
        onTriggered: controller.checkDate()
    }

    ColumnLayout {
        anchors.fill: parent
        spacing: 0

        Item {
            Layout.fillWidth: true
            Layout.preferredHeight: 120

            Row {
                id: brand
                anchors.horizontalCenter: parent.horizontalCenter
                anchors.top: parent.top
                anchors.topMargin: 17
                spacing: 6
                InkText {
                    text: "하루 랜덤 미션"
                    height: 49
                    font.pixelSize: 31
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
            Layout.fillWidth: true
            Layout.leftMargin: 21
            Layout.rightMargin: 21
            Layout.topMargin: 8
            spacing: 5
            background: Item {}
            onCurrentIndexChanged: {
                controller.refresh()
            }

            Repeater {
                model: ["오늘의 미션", "미션 목록", "기록"]
                delegate: TabButton {
                    id: tab
                    required property string modelData
                    required property int index
                    objectName: ["todayTab", "catalogTab", "historyTab"][index]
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
            InkText {
                Layout.fillWidth: true
                text: controller.error
                wrapMode: Text.WordWrap
                color: window.rose
            }
            PaperButton { text: "다시 시도"; onClicked: controller.refresh() }
        }

        StackLayout {
            Layout.fillWidth: true
            Layout.fillHeight: true
            Layout.margins: 21
            Layout.topMargin: 16
            currentIndex: tabs.currentIndex

            PageScroll {
                objectName: "todayPage"
                ColumnLayout {
                    width: parent.width
                    spacing: 10

                    PaperHeading {
                        Layout.alignment: Qt.AlignHCenter
                        title: controller.daily.missionId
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
                                fill: controller.missionType === modelData.key
                                    ? window.plum : window.lilac
                                textColor: controller.missionType === modelData.key
                                    ? "white" : window.ink
                                onClicked: {
                                    window.selectedDifficulty = ""
                                    controller.setMissionType(modelData.key)
                                }
                            }
                        }
                    }

                    ColumnLayout {
                        visible: !controller.daily.missionId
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
                            onClicked: controller.pick(window.drawDifficulty)
                        }
                        InkText {
                            Layout.fillWidth: true
                            visible: !window.drawDifficulty
                            text: "추첨할 수 있는 활성 미션이 없어요. 미션관리에서 추가하거나 활성화해 주세요."
                            wrapMode: Text.Wrap
                            color: window.muted
                        }
                    }

                    ColumnLayout {
                        visible: !!controller.daily.missionId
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
                            text: controller.daily.completed ? "완료됨"
                                : controller.verifying ? "사진 확인 중..." : "사진으로 인증하고 완료"
                            enabled: !controller.daily.completed && !controller.verifying
                            onClicked: proofDialog.open()
                        }

                        PaperButton {
                            objectName: "rerollButton"
                            Layout.alignment: Qt.AlignHCenter
                            visible: controller.adminUnlocked
                            implicitHeight: 37
                            font.pixelSize: 13
                            text: "난이도 선택 후 다시 뽑기"
                            fill: window.lilac
                            textColor: window.ink
                            enabled: !controller.verifying
                            onClicked: rerollDialog.open()
                        }

                        InkText {
                            Layout.alignment: Qt.AlignHCenter
                            Layout.fillWidth: true
                            visible: controller.daily.completed || controller.verificationMessage.length > 0
                            text: controller.daily.completed ? "완료 도장이 찍혔어요!" : controller.verificationMessage
                            color: controller.verifying ? window.muted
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
                        Layout.alignment: Qt.AlignHCenter
                        title: "미션 목록"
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
                                { key: "team", label: "팀" },
                            ]
                            delegate: PaperButton {
                                required property var modelData
                                objectName: "catalog-filter-" + modelData.key
                                Layout.fillWidth: true
                                implicitHeight: 36
                                font.pixelSize: 12
                                text: modelData.label
                                fill: window.catalogScopeFilter === modelData.key
                                    ? window.plum : window.lilac
                                textColor: window.catalogScopeFilter === modelData.key
                                    ? "white" : window.ink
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
                        Layout.alignment: Qt.AlignHCenter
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
                                    Layout.preferredWidth: 36
                                    implicitHeight: 33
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
                                    Layout.preferredWidth: 36
                                    implicitHeight: 33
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
                                        Layout.preferredHeight: 24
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

                    RowLayout {
                        visible: window.visibleHistoryRecords.length > 0 || !!window.calendarSelection
                        Layout.fillWidth: true
                        spacing: 9
                        ListView {
                            id: recordList
                            objectName: "recordList"
                            Layout.preferredWidth: 146
                            Layout.preferredHeight: 108
                            clip: true
                            spacing: 3
                            model: window.visibleHistoryRecords
                            delegate: PaperButton {
                                required property var modelData
                                required property int index
                                width: ListView.view.width
                                implicitHeight: 32
                                font.pixelSize: 11
                                text: modelData.date + (modelData.completed ? "  완료" : "  미완료")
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
                            readonly property var entry: window.calendarSelection
                                ? controller.records.find(record => record.date === window.calendarSelection)
                                : window.visibleHistoryRecords[recordList.currentIndex] || window.visibleHistoryRecords[0]
                            Layout.fillWidth: true
                            Layout.minimumHeight: 108
                            radius: 9
                            color: window.card
                            border.color: window.edge
                            ColumnLayout {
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
                            }
                        }
                    }
                }
            }
        }
    }
}
