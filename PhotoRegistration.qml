import QtQuick
import QtQuick.Controls
import QtQuick.Layouts

Dialog {
    id: registration
    objectName: "photoRegistrationDialog"
    required property QtObject verifier
    required property bool mobile
    required property color cardColor
    required property color borderColor
    required property color ink
    property bool showingCamera: false
    property bool requestingCamera: false
    property string cameraStatus: ""
    readonly property bool capturing: !!cameraLoader.item && cameraLoader.item.takingPhoto
    modal: true
    title: "AI 사진 인증 등록"
    closePolicy: capturing ? Popup.NoAutoClose : Popup.CloseOnEscape
    onClosed: showingCamera = false
    onOpened: cameraStatus = ""

    background: Rectangle { color: registration.cardColor; radius: 12; border.color: registration.borderColor }

    Loader {
        id: qrFile
        source: registration.mobile ? "" : "PhotoFileDialog.qml"
        onLoaded: item.title = "등록 QR 이미지 선택"
    }
    Connections {
        target: qrFile.item
        function onAccepted() {
            if (!registration.visible)
                return
            registration.showingCamera = false
            registration.cameraStatus = ""
            registration.verifier.registerQrFile(qrFile.item.selectedFile)
        }
    }
    Connections {
        target: registration.verifier
        function onCameraReady() {
            if (!registration.requestingCamera)
                return
            registration.requestingCamera = false
            if (registration.visible)
                registration.showingCamera = true
        }
        function onCameraDenied() {
            if (!registration.requestingCamera)
                return
            registration.requestingCamera = false
            if (registration.visible) {
                registration.showingCamera = false
                registration.cameraStatus = "기기 설정에서 카메라 권한을 허용해 주세요."
            }
        }
        function onRegistrationCameraCaptured(path) {
            registration.requestingCamera = false
            if (registration.visible)
                registration.verifier.registerQrCapture(path)
            else
                registration.verifier.discardCapture(path)
        }
        function onCameraFailed(message) {
            if (!registration.requestingCamera)
                return
            registration.requestingCamera = false
            if (registration.visible) {
                registration.showingCamera = false
                registration.cameraStatus = message
            }
        }
    }

    contentItem: ColumnLayout {
        spacing: 8
        Label {
            Layout.fillWidth: true
            wrapMode: Text.Wrap
            color: registration.ink
            text: registration.verifier.configured
                ? "이 기기가 등록되어 있어요. 미션 사진을 찍으면 바로 AI 판정을 요청해요."
                : "팀에서 받은 등록 QR을 카메라로 읽어 주세요. 등록은 기기당 한 번 하면 돼요."
        }
        Loader {
            id: cameraLoader
            Layout.fillWidth: true
            Layout.preferredHeight: active ? Math.min(195, registration.availableWidth * 0.52) + 45 : 0
            active: registration.showingCamera && !registration.mobile
            visible: active
            source: active ? "CameraProof.qml" : ""
            onLoaded: {
                item.destination = registration.verifier.capturePath()
                item.captureLabel = "QR 촬영"
            }
            onStatusChanged: {
                if (status === Loader.Error) {
                    registration.showingCamera = false
                    registration.cameraStatus = "카메라를 열 수 없어요. 다시 시도해 주세요."
                }
            }
        }
        Connections {
            target: cameraLoader.item
            function onPhotoSaved(path) {
                registration.showingCamera = false
                registration.verifier.registerQrCapture(path)
            }
            function onCameraError(message) {
                registration.showingCamera = false
                registration.cameraStatus = message
            }
        }
        Label {
            objectName: "photoRegistrationStatus"
            Layout.fillWidth: true
            wrapMode: Text.Wrap
            color: registration.ink
            textFormat: Text.PlainText
            text: registration.cameraStatus || registration.verifier.registrationMessage
            visible: text.length > 0
        }
        Flow {
            Layout.fillWidth: true
            Layout.preferredHeight: childrenRect.height
            spacing: 6
            Button {
                objectName: "scanPhotoRegistrationQr"
                text: "QR 촬영"
                visible: !registration.verifier.configured && !registration.showingCamera
                enabled: !registration.verifier.registrationBusy && !registration.requestingCamera
                onClicked: {
                    registration.cameraStatus = ""
                    registration.requestingCamera = true
                    registration.verifier.requestRegistrationCamera()
                }
            }
            Button {
                text: "QR 이미지 선택"
                visible: !registration.mobile && !registration.verifier.configured
                enabled: !!qrFile.item && !registration.capturing && !registration.verifier.registrationBusy
                onClicked: qrFile.item.open()
            }
            Button { text: "닫기"; enabled: !registration.capturing; onClicked: registration.close() }
        }
    }
}
