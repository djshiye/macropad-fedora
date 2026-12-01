import QtQuick

// .card: surface, radius 20, padding 18/20/20 and the layered audius card shadow
// (an inset hairline, a tight 1px shadow and a soft 14px/34px one).
Item {
    id: root
    default property alias content: inner.data
    property real radius: Theme.cardRadius
    property color color: Theme.surface
    property real padTop: Theme.padTop
    property real padX: Theme.padX
    property real padBottom: Theme.padBottom
    property alias contentItem: inner

    implicitHeight: inner.childrenRect.height + padTop + padBottom

    Repeater {       // soft layered shadow (avoids re-blurring full-card FBOs on height animations)
        model: 4
        delegate: Rectangle {
            required property int index
            anchors.fill: parent
            anchors.margins: -index * 4
            anchors.topMargin: 8 - index * 3
            anchors.bottomMargin: -12 - index * 4
            radius: root.radius + index * 4
            color: "black"
            opacity: Theme.shadowSoft * (0.28 - index * 0.06)
        }
    }
    Rectangle {      // tight shadow
        anchors.fill: parent
        anchors.topMargin: 1
        anchors.bottomMargin: -1
        radius: root.radius
        color: Qt.rgba(0, 0, 0, Theme.shadowTight * 0.6)
    }
    Rectangle {
        id: face
        anchors.fill: parent
        radius: root.radius
        color: root.color
        border.width: 1
        border.color: Theme.dark ? Qt.rgba(1, 1, 1, 0.055) : Qt.rgba(0, 0, 0, 0.045)
        Behavior on color { ColorAnimation { duration: Theme.tMed } }
        Rectangle {      // top inner highlight (dark only)
            visible: Theme.dark
            x: root.radius; width: parent.width - 2 * root.radius; y: 1; height: 1
            color: Qt.rgba(1, 1, 1, 0.035)
        }
    }
    Item {
        id: inner
        x: root.padX
        y: root.padTop
        width: root.width - 2 * root.padX
        height: Math.max(0, root.height - root.padTop - root.padBottom)
    }
}
