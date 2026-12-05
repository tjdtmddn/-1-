import QtQuick.Dialogs

FileDialog {
    objectName: "proofFileDialog"
    title: "인증할 이미지 선택"
    nameFilters: ["이미지 (*.jpg *.jpeg *.png *.webp)"]
}
