import QtQuick.Dialogs

FileDialog {
    objectName: "proofFileDialog"
    title: "인증샷으로 등록할 이미지 선택"
    nameFilters: ["이미지 (*.jpg *.jpeg *.png *.webp)"]
}
