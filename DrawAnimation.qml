import QtQuick
import QtQuick.Controls
import QtQuick.Layouts

ColumnLayout {
    id: motion
    objectName: "drawMotion"

    required property color ink
    required property color plum
    required property color muted
    required property color lilac
    required property color card
    required property color edge
    required property string uiFont

    property bool active: false
    property string mode: ""
    spacing: 9
    visible: active

    function start(kind) {
        mode = kind
        active = true
        if (kind === "dice")
            diceRoll.restart()
        else if (kind === "ball")
            ballRoll.restart()
        else
            foil.reset()
    }

    function finish() {
        active = false
        diceRoll.stop()
        ballRoll.stop()
        scratchReveal.stop()
    }

    Rectangle {
        id: stage
        Layout.fillWidth: true
        implicitHeight: 193
        color: motion.card
        border.color: motion.edge
        radius: 12

        Item {
            anchors.fill: parent
            visible: motion.active && motion.mode === "dice"
            objectName: "diceMotion"

            Rectangle {
                anchors.horizontalCenter: parent.horizontalCenter
                anchors.bottom: parent.bottom
                anchors.bottomMargin: 32
                width: 90
                height: 13
                radius: height / 2
                color: motion.lilac
            }
            Doodle {
                id: dice
                anchors.centerIn: parent
                anchors.verticalCenterOffset: -6
                width: 116
                height: 101
            }
        }

        Item {
            anchors.fill: parent
            visible: motion.active && motion.mode === "ball"
            objectName: "ballMotion"

            Rectangle {
                id: bowl
                anchors.horizontalCenter: parent.horizontalCenter
                y: 15
                width: 126
                height: 129
                radius: 42
                color: "#efe4f4"
                border.color: motion.plum
                border.width: 2

                Item {
                    id: mixer
                    anchors.fill: parent
                    Repeater {
                        model: ["#f6bcb0", "#d9e6ac", "#eac2ef", "#f5db9f", "#c1dced", "#deb4e5"]
                        delegate: Rectangle {
                            required property int index
                            required property color modelData
                            width: 21
                            height: width
                            radius: width / 2
                            color: modelData
                            border.color: Qt.darker(color, 1.26)
                            x: (mixer.width - width) / 2 + 34 * Math.cos(index * Math.PI / 3)
                            y: (mixer.height - height) / 2 + 34 * Math.sin(index * Math.PI / 3)
                        }
                    }
                }
            }
            Rectangle {
                anchors.horizontalCenter: bowl.horizontalCenter
                y: 146
                width: 122
                height: 17
                radius: 8
                color: motion.plum
            }
            Rectangle {
                id: prize
                anchors.horizontalCenter: bowl.horizontalCenter
                width: 29
                height: width
                radius: width / 2
                color: "#f6bcb0"
                border.color: "#ae665e"
                border.width: 2
            }
        }

        Rectangle {
            id: ticket
            anchors.centerIn: parent
            width: Math.min(stage.width - 36, 324)
            height: 127
            visible: motion.active && motion.mode === "scratch"
            color: "#f8e3cf"
            border.color: motion.edge
            radius: 9

            Text {
                anchors.centerIn: parent
                width: parent.width - 34
                horizontalAlignment: Text.AlignHCenter
                wrapMode: Text.Wrap
                text: "오늘의 미션"
                color: motion.plum
                font.family: motion.uiFont
                font.pixelSize: 22
                font.bold: true
            }

            Canvas {
                id: foil
                objectName: "scratchSurface"
                anchors.fill: parent
                anchors.margins: 10
                property var strokes: []
                property var cleared: new Set()

                function reset() {
                    strokes = []
                    cleared = new Set()
                    requestPaint()
                }

                function scratch(fromX, fromY, toX, toY) {
                    const distance = Math.hypot(toX - fromX, toY - fromY)
                    if (distance < 1)
                        return
                    strokes.push([fromX / width, fromY / height, toX / width, toY / height])
                    const steps = Math.max(1, Math.ceil(distance / 7))
                    for (let step = 0; step <= steps; step++) {
                        const x = fromX + (toX - fromX) * step / steps
                        const y = fromY + (toY - fromY) * step / steps
                        for (let row = 0; row < 4; row++) {
                            for (let column = 0; column < 10; column++) {
                                const dx = (column + 0.5) * width / 10 - x
                                const dy = (row + 0.5) * height / 4 - y
                                if (dx * dx + dy * dy <= 18 * 18)
                                    cleared.add(row * 10 + column)
                            }
                        }
                    }
                    requestPaint()
                    if (cleared.size >= 16 && !scratchReveal.running)
                        scratchReveal.start()
                }

                onWidthChanged: requestPaint()
                onHeightChanged: requestPaint()
                onPaint: {
                    const ctx = getContext("2d")
                    ctx.reset()
                    ctx.clearRect(0, 0, width, height)
                    ctx.fillStyle = "#ddd1e1"
                    ctx.fillRect(0, 0, width, height)
                    ctx.strokeStyle = "#c4b4cc"
                    ctx.lineWidth = 1
                    for (let x = -height; x < width; x += 13) {
                        ctx.beginPath()
                        ctx.moveTo(x, 0)
                        ctx.lineTo(x + height, height)
                        ctx.stroke()
                    }
                    ctx.fillStyle = "#664b67"
                    ctx.font = "bold 16px '" + motion.uiFont + "'"
                    ctx.textAlign = "center"
                    ctx.textBaseline = "middle"
                    ctx.fillText("여기를 긁어 보세요", width / 2, height / 2)
                    ctx.globalCompositeOperation = "destination-out"
                    ctx.strokeStyle = "black"
                    ctx.lineWidth = 36
                    ctx.lineCap = "round"
                    for (const stroke of strokes) {
                        ctx.beginPath()
                        ctx.moveTo(stroke[0] * width, stroke[1] * height)
                        ctx.lineTo(stroke[2] * width, stroke[3] * height)
                        ctx.stroke()
                    }
                }

                MouseArea {
                    objectName: "scratchArea"
                    anchors.fill: parent
                    preventStealing: true
                    cursorShape: Qt.PointingHandCursor
                    property real previousX: 0
                    property real previousY: 0
                    onPressed: mouse => {
                        previousX = mouse.x
                        previousY = mouse.y
                    }
                    onPositionChanged: mouse => {
                        if (pressed) {
                            foil.scratch(previousX, previousY, mouse.x, mouse.y)
                            previousX = mouse.x
                            previousY = mouse.y
                        }
                    }
                }
            }
        }
    }

    Text {
        Layout.fillWidth: true
        horizontalAlignment: Text.AlignHCenter
        wrapMode: Text.Wrap
        text: motion.mode === "scratch" ? "은색 부분을 드래그하면 미션이 열려요." : "오늘의 미션을 꺼내고 있어요."
        color: motion.muted
        font.family: motion.uiFont
        font.pixelSize: 13
    }

    Button {
        objectName: "skipDrawAnimation"
        Layout.alignment: Qt.AlignHCenter
        text: "결과 바로 보기"
        onClicked: motion.finish()
        font.family: motion.uiFont
        font.bold: true
        background: Rectangle {
            radius: 7
            color: motion.lilac
            border.color: parent.visualFocus ? motion.plum : motion.edge
        }
    }

    SequentialAnimation {
        id: diceRoll
        ParallelAnimation {
            NumberAnimation { target: dice; property: "rotation"; from: -70; to: 360; duration: 1020; easing.type: Easing.OutCubic }
            SequentialAnimation {
                NumberAnimation { target: dice; property: "anchors.verticalCenterOffset"; from: 26; to: -33; duration: 430; easing.type: Easing.OutQuad }
                NumberAnimation { target: dice; property: "anchors.verticalCenterOffset"; to: -6; duration: 590; easing.type: Easing.OutBounce }
            }
        }
        PauseAnimation { duration: 180 }
        ScriptAction { script: motion.finish() }
    }

    SequentialAnimation {
        id: ballRoll
        PropertyAction { target: prize; property: "opacity"; value: 0 }
        NumberAnimation { target: mixer; property: "rotation"; from: 0; to: 630; duration: 890; easing.type: Easing.InOutQuad }
        PropertyAction { target: prize; property: "opacity"; value: 1 }
        NumberAnimation { target: prize; property: "y"; from: 113; to: 152; duration: 330; easing.type: Easing.OutBounce }
        PauseAnimation { duration: 170 }
        ScriptAction { script: motion.finish() }
    }

    Timer {
        id: scratchReveal
        interval: 250
        onTriggered: if (motion.active && motion.mode === "scratch") motion.finish()
    }
}
