import QtQuick
import QtQuick.Controls
import QtQuick.Layouts
import QtMultimedia

ColumnLayout {
    id: cameraPanel
    objectName: "cameraPreview"
    property string destination: ""
    property bool takingPhoto: false
    property string selectedCameraId: ""
    readonly property int cameraIndex: {
        const inputs = devices.videoInputs
        let defaultIndex = inputs.length ? 0 : -1
        for (let index = 0; index < inputs.length; index++) {
            if (inputs[index].id === selectedCameraId)
                return index
            if (inputs[index].id === devices.defaultVideoInput.id)
                defaultIndex = index
        }
        return defaultIndex
    }
    signal photoSaved(string path)
    signal cameraError(string message)

    MediaDevices { id: devices }

    CaptureSession {
        camera: Camera {
            cameraDevice: cameraPanel.cameraIndex >= 0
                ? devices.videoInputs[cameraPanel.cameraIndex] : devices.defaultVideoInput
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

    ComboBox {
        objectName: "missionCameraDevice"
        Layout.fillWidth: true
        visible: devices.videoInputs.length > 1
        enabled: !cameraPanel.takingPhoto
        Accessible.name: "카메라 선택"
        model: {
            const names = []
            for (const device of devices.videoInputs)
                names.push(device.description)
            return names
        }
        currentIndex: cameraPanel.cameraIndex
        onActivated: index => cameraPanel.selectedCameraId = devices.videoInputs[index].id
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
        text: cameraPanel.takingPhoto ? "촬영 중" : "촬영하고 등록"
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
