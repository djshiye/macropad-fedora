import QtQuick
import QtQuick.Templates as T

// "Add step": a plain button that opens a menu of step types.
Btn {
    id: root
    property var stepTypes: []
    kind: "plain"
    iconName: "plus"
    onClicked: menu.opened ? menu.close() : menu.open()
    Popover {
        id: menu
        property real maxListHeight: 380
        property bool openUp: false
        y: openUp ? -(height + 6) : root.height + 6
        width: 230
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
            list.currentIndex = list.count > 0 ? 0 : -1
            list.forceActiveFocus()
        }
        contentItem: ListView {
            id: list
            implicitHeight: Math.min(contentHeight, menu.maxListHeight)
            clip: true
            model: root.stepTypes
            spacing: 1
            keyNavigationEnabled: true
            boundsBehavior: Flickable.StopAtBounds
            Keys.onReturnPressed: if (currentIndex >= 0 && currentIndex < root.stepTypes.length) { const id = root.stepTypes[currentIndex].id; menu.close(); backend.addStep(id) }
            Keys.onEnterPressed: if (currentIndex >= 0 && currentIndex < root.stepTypes.length) { const id = root.stepTypes[currentIndex].id; menu.close(); backend.addStep(id) }
            Keys.onSpacePressed: if (currentIndex >= 0 && currentIndex < root.stepTypes.length) { const id = root.stepTypes[currentIndex].id; menu.close(); backend.addStep(id) }
            delegate: MenuItem {
                required property int index
                required property var modelData
                width: ListView.view.width
                text: modelData.label
                iconName: modelData.icon
                highlighted: ListView.isCurrentItem && list.activeFocus
                onClicked: { menu.close(); backend.addStep(modelData.id) }
            }
        }
    }
}
