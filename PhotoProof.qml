import QtQuick
import QtQuick.Controls
import QtQuick.Dialogs
import QtQuick.Layouts

Dialog {
    id: proof
    objectName: "photoProofDialog"
    required property QtObject controller
    readonly property QtObject verifier: controller.photoVerifier
    required property color cardColor
    required property color borderColor
    required property color ink
    property bool showingCamera: false
    property string status: ""
    modal: true
    title: "사진으로 미션 인증"
    closePolicy: Popup.CloseOnEscape

    onOpened: {
        endpointInput.text = verifier.endpoint
        status = ""
    }
    onClosed: showingCamera = false

    background: Rectangle { color: proof.cardColor; radius: 12; border.color: proof.borderColor }

    Connections {
        target: proof.verifier
        function onCameraReady() {
            if (proof.visible)
                proof.showingCamera = true
        }
        function onCameraDenied() { proof.status = "카메라 권한을 허용하거나 사진 파일을 선택해 주세요." }
    }

    FileDialog {
        id: photoFile
        title: "미션 인증 사진 선택"
        fileMode: FileDialog.OpenFile
        nameFilters: ["사진 (*.jpg *.jpeg *.png *.webp)"]
        onAccepted: proof.controller.verifyPhoto(selectedFile)
    }

    contentItem: ColumnLayout {
        spacing: 7

        Label {
            Layout.fillWidth: true
            text: "선택하거나 촬영한 사진을 인증 서버에 보내 완료 여부를 확인해요."
            wrapMode: Text.Wrap
            color: proof.ink
        }

        TextField {
            id: endpointInput
            objectName: "verificationEndpoint"
            Layout.fillWidth: true
            placeholderText: "서버 주소 (https://…/verify)"
            inputMethodHints: Qt.ImhUrlCharactersOnly | Qt.ImhNoAutoUppercase
            Accessible.name: "사진 인증 서버 주소"
        }
        TextField {
            id: tokenInput
            objectName: "verificationToken"
            Layout.fillWidth: true
            placeholderText: "서버 접속 토큰"
            echoMode: TextInput.Password
            Accessible.name: "인증 서버 접속 토큰"
        }
        Button {
            objectName: "saveVerificationSettings"
            text: "서버 연결 설정"
            enabled: !proof.verifier.busy
            onClicked: {
                if (proof.verifier.configure(endpointInput.text, tokenInput.text)) {
                    tokenInput.clear()
                    proof.status = "사진을 선택하거나 촬영해 주세요."
                } else {
                    proof.status = "서버 주소와 접속 토큰을 확인해 주세요."
                }
            }
        }

        Loader {
            id: cameraLoader
            Layout.fillWidth: true
            Layout.preferredHeight: proof.showingCamera ? Math.min(200, proof.availableWidth * 0.52) + 45 : 0
            visible: proof.showingCamera
            source: proof.showingCamera ? "CameraProof.qml" : ""
            onLoaded: item.destination = proof.verifier.capturePath()
            onStatusChanged: {
                if (status === Loader.Error)
                    proof.status = "카메라를 불러올 수 없어요. 사진 파일을 선택해 주세요."
            }
        }
        Connections {
            target: cameraLoader.item
            function onPhotoSaved(path) {
                proof.controller.verifyCapture(path)
                proof.showingCamera = false
            }
            function onCameraError(message) {
                proof.status = message
                proof.showingCamera = false
            }
        }

        Label {
            objectName: "photoProofStatus"
            Layout.fillWidth: true
            color: proof.ink
            wrapMode: Text.Wrap
            textFormat: Text.PlainText
            text: proof.verifier.busy ? "사진을 확인하고 있어요."
                  : (proof.status || proof.controller.photoStatus)
            visible: text.length > 0
        }
        Flow {
            Layout.fillWidth: true
            Layout.preferredHeight: childrenRect.height
            spacing: 6

            Button {
                objectName: "photoCameraButton"
                text: "카메라 열기"
                enabled: proof.verifier.configured && !proof.verifier.busy && !proof.controller.daily.completed
                onClicked: {
                    proof.status = ""
                    proof.verifier.requestCamera()
                }
            }
            Button {
                objectName: "photoFileButton"
                text: "사진 파일 선택"
                enabled: proof.verifier.configured && !proof.verifier.busy && !proof.controller.daily.completed
                onClicked: {
                    proof.status = ""
                    proof.showingCamera = false
                    photoFile.open()
                }
            }
            Button { text: "닫기"; onClicked: proof.close() }
        }
    }
}
