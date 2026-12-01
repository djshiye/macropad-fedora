import QtQuick
import QtQuick.Layouts
import QtQuick.Templates as T

// A drop-down chooser that opens a glass menu. model: [{id, label, icon}]
T.AbstractButton {
    id: root
    property var model: []
    property string currentId: ""
    property string placeholder: "Choose…"
    signal picked(string id)
    readonly property var current: {
        for (let i = 0; i < model.length; i++)
            if (String(model[i].id) === String(currentId)) return model[i]
        return null
    }
    implicitHeight: 34
    implicitWidth: 220
    hoverEnabled: true
    focusPolicy: Qt.StrongFocus
    Accessible.role: Accessible.ComboBox
    Accessible.name: current ? current.label : placeholder
    onClicked: menu.opened ? menu.close() : menu.open()

    background: Rectangle {
        radius: 9
        color: root.hovered || menu.opened ? Theme.fill2 : Theme.fill
        border.width: 1
        border.color: menu.opened ? Theme.accent : Theme.hairline
        Behavior on color { ColorAnimation { duration: Theme.tFast } }
        FocusRing { shown: root.visualFocus; baseRadius: 9 }
    }
    contentItem: RowLayout {
        spacing: 9
        Item { Layout.preferredWidth: 1 }
        Icon {
            visible: root.current !== null && !!root.current.icon
            name: root.current && root.current.icon ? root.current.icon : ""
            size: 16
            color: Theme.text2
        }
        Text {
            Layout.fillWidth: true
            text: root.current ? root.current.label : root.placeholder
            elide: Text.ElideRight
            font.pixelSize: Theme.fsBody
            font.weight: Font.Medium
            color: root.current ? Theme.text : Theme.text3
        }
        Icon {
            name: "chevronDown"
            size: 14
            color: Theme.text2
            rotation: menu.opened ? 180 : 0
            Behavior on rotation { NumberAnimation { duration: Theme.tMed; easing.type: Easing.BezierSpline; easing.bezierCurve: Theme.easeOut } }
        }
        Item { Layout.preferredWidth: 2 }
    }

    Popover {
        id: menu
        property real maxListHeight: 380
        property bool openUp: false
        y: openUp ? -(height + 6) : root.height + 6
        width: Math.max(root.width, 240)
        transformOrigin: openUp ? T.Popup.Bottom : T.Popup.Top
        onAboutToShow: {
            const ov = root.T.Overlay.overlay
            if (ov) {
                const pt = root.mapToItem(ov, 0, 0)
                const below = ov.height - (pt.y + root.height + 6) - 12
                const above = pt.y - 6 - 12
                const want = Math.min(list.contentHeight + 12, 392)
                openUp = below < want && above > below
                maxListHeight = Math.max(80, Math.min(380, (openUp ? above : below) - 12))
            } else {
                openUp = false
                maxListHeight = 380
            }
        }
        onOpened: {
            let idx = -1
            for (let i = 0; i < root.model.length; i++) {
                if (String(root.model[i].id) === String(root.currentId)) { idx = i; break }
            }
            list.currentIndex = idx >= 0 ? idx : (list.count > 0 ? 0 : -1)
            if (list.currentIndex >= 0)
                list.positionViewAtIndex(list.currentIndex, ListView.Contain)
            list.forceActiveFocus()
        }
        contentItem: ListView {
            id: list
            implicitHeight: Math.min(contentHeight, menu.maxListHeight)
            clip: true
            model: root.model
            spacing: 1
            keyNavigationEnabled: true
            boundsBehavior: Flickable.StopAtBounds
            Keys.onReturnPressed: if (currentIndex >= 0 && currentIndex < root.model.length) { const id = String(root.model[currentIndex].id); menu.close(); root.picked(id) }
            Keys.onEnterPressed: if (currentIndex >= 0 && currentIndex < root.model.length) { const id = String(root.model[currentIndex].id); menu.close(); root.picked(id) }
            Keys.onSpacePressed: if (currentIndex >= 0 && currentIndex < root.model.length) { const id = String(root.model[currentIndex].id); menu.close(); root.picked(id) }
            delegate: MenuItem {
                required property int index
                required property var modelData
                width: ListView.view.width
                text: modelData.label
                iconName: modelData.icon || ""
                current: String(modelData.id) === String(root.currentId)
                highlighted: ListView.isCurrentItem && list.activeFocus
                onClicked: { menu.close(); root.picked(String(modelData.id)) }
            }
        }
    }
}
