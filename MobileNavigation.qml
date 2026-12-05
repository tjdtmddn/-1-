import QtQuick
import QtQuick.Controls
import QtQuick.Layouts

Rectangle {
    id: navigation

    required property int selected
    required property color textColor
    required property color muted
    required property color indicator
    required property color divider
    property bool rail: false
    signal navigationRequested(int index)

    implicitWidth: rail ? 88 : 320
    implicitHeight: rail ? 0 : 72

    Rectangle {
        anchors.top: parent.top
        anchors.right: parent.right
        width: navigation.rail ? 1 : parent.width
        height: navigation.rail ? parent.height : 1
        color: navigation.divider
    }

    GridLayout {
        anchors.fill: parent
        anchors.margins: 4
        columns: navigation.rail ? 1 : 4
        rowSpacing: 4
        columnSpacing: 0

        Repeater {
            model: ["오늘의 미션", "미션 목록", "기록", "팀"]
            delegate: Button {
                id: entry
                required property string modelData
                required property int index
                readonly property color glyph: checked ? navigation.textColor : navigation.muted
                objectName: (navigation.rail ? "railTab" : "mobileTab") + index
                Layout.fillWidth: true
                Layout.preferredWidth: 1
                Layout.preferredHeight: 60
                Layout.alignment: Qt.AlignTop
                text: modelData
                checked: navigation.selected === index
                Accessible.role: Accessible.PageTab
                Accessible.name: modelData
                onClicked: navigation.navigationRequested(index)

                background: Item {}
                contentItem: Column {
                    spacing: 2
                    Rectangle {
                        anchors.horizontalCenter: parent.horizontalCenter
                        width: Math.min(parent.width, 56)
                        height: 30
                        radius: 15
                        color: entry.checked || entry.down ? navigation.indicator : "transparent"
                        border.color: entry.visualFocus ? navigation.textColor : "transparent"

                        Canvas {
                            id: icon
                            anchors.centerIn: parent
                            width: 24
                            height: 24
                            property color stroke: entry.glyph
                            onStrokeChanged: requestPaint()
                            onPaint: {
                                const ctx = getContext("2d")
                                ctx.reset()
                                ctx.clearRect(0, 0, width, height)
                                ctx.strokeStyle = stroke
                                ctx.lineWidth = 1.8
                                ctx.lineJoin = "round"
                                ctx.lineCap = "round"
                                ctx.beginPath()
                                if (entry.index === 0) {
                                    ctx.moveTo(3, 11)
                                    ctx.lineTo(12, 4)
                                    ctx.lineTo(21, 11)
                                    ctx.moveTo(5, 10)
                                    ctx.lineTo(5, 20)
                                    ctx.lineTo(10, 20)
                                    ctx.lineTo(10, 15)
                                    ctx.lineTo(14, 15)
                                    ctx.lineTo(14, 20)
                                    ctx.lineTo(19, 20)
                                    ctx.lineTo(19, 10)
                                } else if (entry.index === 1) {
                                    for (let y = 6; y <= 18; y += 6) {
                                        ctx.moveTo(4, y)
                                        ctx.lineTo(5, y)
                                        ctx.moveTo(9, y)
                                        ctx.lineTo(20, y)
                                    }
                                } else if (entry.index === 2) {
                                    ctx.rect(4, 6, 16, 14)
                                    ctx.moveTo(4, 10)
                                    ctx.lineTo(20, 10)
                                    ctx.moveTo(8, 4)
                                    ctx.lineTo(8, 8)
                                    ctx.moveTo(16, 4)
                                    ctx.lineTo(16, 8)
                                } else {
                                    ctx.moveTo(13, 8)
                                    ctx.arc(9, 8, 4, 0, 2 * Math.PI)
                                    ctx.moveTo(16, 5)
                                    ctx.arc(16, 8, 3, -Math.PI / 2, Math.PI / 2)
                                    ctx.moveTo(3, 20)
                                    ctx.quadraticCurveTo(3, 14, 9, 14)
                                    ctx.quadraticCurveTo(15, 14, 15, 20)
                                    ctx.moveTo(16, 14)
                                    ctx.quadraticCurveTo(21, 14, 21, 20)
                                }
                                ctx.stroke()
                            }
                        }
                    }

                    Label {
                        width: parent.width
                        horizontalAlignment: Text.AlignHCenter
                        text: entry.text
                        color: entry.glyph
                        font.pixelSize: 11
                        font.bold: entry.checked
                        elide: Text.ElideRight
                    }
                }
            }
        }

        Item {
            visible: navigation.rail
            Layout.fillHeight: true
        }
    }
}
