import QtQuick
import QtQuick.Effects

// The SDINNOVATION pad: six keycaps and the wheel on a device body. Click selects; live presses flash.
Item {
    id: root
    property var items: []
    property string selected: ""
    property real k: 1.0
    signal picked(string id)

    function itemFor(id) {
        for (let i = 0; i < items.length; i++)
            if (items[i].id === id) return items[i]
        return ({})
    }
    function flash(id) {
        for (let i = 0; i < keys.count; i++)
            if (keys.itemAt(i) && keys.itemAt(i).item.id === id) keys.itemAt(i).flash()
        if (id === "wheel_left") wl.flash()
        if (id === "wheel_press") wp.flash()
        if (id === "wheel_right") wr.flash()
    }

    implicitWidth: body.width
    implicitHeight: body.height + 8

    Rectangle {      // body shadow: the device sits on the card
        x: body.x; y: body.y; width: body.width; height: body.height
        radius: body.radius
        color: Theme.padBody
        layer.enabled: true
        layer.effect: MultiEffect {
            shadowEnabled: true
            shadowColor: Qt.rgba(0, 0, 0, Theme.dark ? 0.5 : 0.16)
            shadowVerticalOffset: 8 * root.k
            shadowBlur: 0.8
            blurMax: 28
        }
    }
    Rectangle {
        id: body
        readonly property real inset: 20 * root.k
        width: grid.width + wheel.width + 3 * inset + 6 * root.k
        height: Math.max(grid.height, wheel.height) + 2 * inset + 22 * root.k
        radius: 26 * root.k
        gradient: Gradient {
            GradientStop { position: 0; color: Theme.mix(Theme.padBody, Theme.dark ? "#ffffff" : "#ffffff", Theme.dark ? 0.04 : 0.35) }
            GradientStop { position: 1; color: Theme.padBody }
        }
        border.width: 1
        border.color: Theme.dark ? Qt.rgba(1, 1, 1, 0.08) : Qt.rgba(0, 0, 0, 0.08)
        Rectangle {
            x: body.radius; width: body.width - 2 * body.radius; y: 1; height: 1
            color: Qt.rgba(1, 1, 1, Theme.dark ? 0.06 : 0.8)
        }

        Grid {
            id: grid
            x: body.inset
            y: body.inset + (Math.max(grid.height, wheel.height) - grid.height) / 2
            columns: 3
            spacing: 10 * root.k
            Repeater {
                id: keys
                model: 6
                delegate: PadKey {
                    required property int index
                    readonly property var itemData: index < root.items.length ? root.items[index] : ({})
                    item: itemData
                    k: root.k
                    selected: root.selected === (itemData.id || "")
                    onClicked: if (itemData.id) root.picked(itemData.id)
                }
            }
        }
        Rectangle {      // a seam between keys and wheel
            x: grid.x + grid.width + body.inset / 2 + 3 * root.k
            y: body.inset
            width: 1
            height: Math.max(grid.height, wheel.height)
            color: Theme.hairline
        }
        Column {
            id: wheel
            x: grid.x + grid.width + body.inset + 6 * root.k
            y: body.inset + (Math.max(grid.height, wheel.height) - wheel.height) / 2
            spacing: 8 * root.k
            WheelControl {
                id: wl
                anchors.horizontalCenter: parent.horizontalCenter
                item: root.itemFor("wheel_left"); k: root.k
                selected: root.selected === "wheel_left"
                onClicked: root.picked("wheel_left")
            }
            WheelControl {
                id: wp
                anchors.horizontalCenter: parent.horizontalCenter
                knob: true
                item: root.itemFor("wheel_press"); k: root.k
                selected: root.selected === "wheel_press"
                onClicked: root.picked("wheel_press")
            }
            WheelControl {
                id: wr
                anchors.horizontalCenter: parent.horizontalCenter
                item: root.itemFor("wheel_right"); k: root.k
                selected: root.selected === "wheel_right"
                onClicked: root.picked("wheel_right")
            }
        }
        Text {
            anchors.horizontalCenter: parent.horizontalCenter
            anchors.bottom: parent.bottom
            anchors.bottomMargin: 9 * root.k
            text: "SIDE-KEYBOARD"
            font.pixelSize: Math.max(8, 9 * root.k)
            font.weight: Font.DemiBold
            font.letterSpacing: 2.4 * root.k
            color: Theme.text3
            opacity: 0.8
        }
    }
}
