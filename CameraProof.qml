import QtQuick
import QtQuick.Controls
import QtQuick.Layouts
import QtMultimedia

ColumnLayout {
    id: cameraPanel
    objectName: "cameraPreview"
    property string destination: ""
    property bool takingPhoto: false
    signal photoSaved(string path)
    signal cameraError(string message)
    property string captureLabel: "촬영하고 인증"

    MediaDevices { id: devices }

    CaptureSession {
        camera: Camera {
            cameraDevice: devices.defaultVideoInput
            active: devices.videoInputs.length > 0
            onErrorOccurred: cameraPanel.cameraError("카메라를 사용할 수 없어요. 다시 시도해 주세요.")
        }
        imageCapture: ImageCapture {
            id: shot
            fileFormat: ImageCapture.JPEG
            onImageSaved: (requestId, fileName) => {
                cameraPanel.takingPhoto = false
                cameraPanel.photoSaved(fileName)
            }
            onErrorOccurred: {
                cameraPanel.takingPhoto = false
                cameraPanel.cameraError("사진을 저장할 수 없어요. 다시 시도해 주세요.")
            }
        }
        videoOutput: preview
    }

    VideoOutput {
        id: preview
        Layout.fillWidth: true
        Layout.fillHeight: true
        fillMode: VideoOutput.PreserveAspectFit
    }

    Label {
        visible: devices.videoInputs.length === 0
        Layout.fillWidth: true
        wrapMode: Text.Wrap
        text: "사용할 수 있는 카메라가 없어요."
    }

    Button {
        objectName: "captureMissionPhoto"
        Layout.alignment: Qt.AlignHCenter
        text: cameraPanel.takingPhoto ? "촬영 중" : cameraPanel.captureLabel
        enabled: shot.readyForCapture && cameraPanel.destination.length > 0 && !cameraPanel.takingPhoto
        onClicked: {
            cameraPanel.takingPhoto = true
            if (shot.captureToFile(cameraPanel.destination) < 0) {
                cameraPanel.takingPhoto = false
                cameraPanel.cameraError("사진을 찍을 수 없어요. 다시 시도해 주세요.")
            }
        }
    }
}
