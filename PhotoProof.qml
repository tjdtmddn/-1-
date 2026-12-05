import QtQuick
import QtQuick.Controls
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
    property bool requestingCamera: false
    readonly property bool capturing: !!cameraLoader.item && cameraLoader.item.takingPhoto
    modal: true
    title: "인증샷 등록"
    closePolicy: capturing ? Popup.NoAutoClose : Popup.CloseOnEscape

    function openCamera() {
        if (verifier.busy || controller.daily.completed
                || requestingCamera || showingCamera)
            return
        status = ""
        if (!verifier.capturePath()) {
            status = "촬영한 사진을 임시 저장할 수 없어요."
            return
        }
        requestingCamera = true
        verifier.requestCamera()
    }

    onClosed: {
        showingCamera = false
        status = ""
    }

    Loader {
        id: proofFile
        source: "PhotoFileDialog.qml"
    }

    Connections {
        target: proofFile.item
        function onAccepted() { proof.controller.registerImage(proofFile.item.selectedFile) }
    }

    background: Rectangle { color: proof.cardColor; radius: 12; border.color: proof.borderColor }

    Connections {
        target: proof.verifier
        function onCameraReady() {
            if (!proof.requestingCamera)
                return
            proof.requestingCamera = false
            if (proof.visible && !proof.verifier.busy
                    && !proof.controller.daily.completed)
                proof.showingCamera = true
        }
        function onCameraDenied() {
            if (!proof.requestingCamera)
                return
            proof.requestingCamera = false
            proof.status = "기기 설정에서 카메라 권한을 허용해 주세요."
        }
        function onCameraCaptured(path) {
            if (!proof.requestingCamera)
                return
            proof.requestingCamera = false
            if (proof.visible) {
                proof.status = ""
                proof.controller.registerCapture(path)
            } else {
                proof.controller.discardCapture(path)
            }
        }
        function onCameraFailed(message) {
            if (!proof.requestingCamera)
                return
            proof.requestingCamera = false
            proof.status = message
        }
    }

    contentItem: ColumnLayout {
        spacing: 7

        Label {
            Layout.fillWidth: true
            text: "사진을 촬영하거나 기기에 저장된 이미지를 선택하세요. 저장하면 미션이 완료돼요."
            wrapMode: Text.Wrap
            color: proof.ink
        }

        Loader {
            id: cameraLoader
            Layout.fillWidth: true
            Layout.preferredHeight: proof.showingCamera ? Math.min(200, proof.availableWidth * 0.52) + 45 : 0
            visible: proof.showingCamera
            source: proof.showingCamera && !proof.controller.mobile ? "CameraProof.qml" : ""
            onLoaded: item.destination = proof.verifier.capturePath()
            onStatusChanged: {
                if (status === Loader.Error) {
                    proof.status = "카메라를 불러올 수 없어요. 다시 시도해 주세요."
                    proof.showingCamera = false
                }
            }
        }
        Connections {
            target: cameraLoader.item
            function onPhotoSaved(path) {
                proof.status = ""
                proof.controller.registerCapture(path)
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
            text: proof.verifier.busy ? "인증샷을 저장하고 있어요."
                  : (proof.status || proof.controller.photoStatus)
            visible: text.length > 0
        }
        Flow {
            Layout.fillWidth: true
            Layout.preferredHeight: childrenRect.height
            spacing: 6

            Button {
                objectName: "photoCameraButton"
                text: "카메라로 촬영"
                visible: !proof.showingCamera && !proof.requestingCamera && !proof.verifier.busy
                    && !proof.controller.daily.completed
                onClicked: proof.openCamera()
            }
            Button {
                objectName: "selectProofImage"
                text: "이미지 선택"
                visible: !proof.controller.daily.completed
                enabled: !!proofFile.item && !proof.capturing && !proof.requestingCamera && !proof.verifier.busy
                onClicked: {
                    proof.showingCamera = false
                    proof.status = ""
                    proofFile.item.open()
                }
            }
            Button { text: "닫기"; enabled: !proof.capturing; onClicked: proof.close() }
        }
    }
}
