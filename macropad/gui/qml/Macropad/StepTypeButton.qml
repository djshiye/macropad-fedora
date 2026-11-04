import QtQuick

// "Add step": a plain button that opens a menu of step types.
Btn {
    id: root
    property var stepTypes: []
    kind: "plain"
    iconName: "plus"
    onClicked: menu.open()
    Popover {
        id: menu
        y: root.height + 6
        width: 230
        onOpened: list.forceActiveFocus()
        contentItem: ListView {
            id: list
            implicitHeight: contentHeight
            model: root.stepTypes
            spacing: 1
            keyNavigationEnabled: true
            delegate: MenuItem {
                required property var modelData
                width: ListView.view.width
                text: modelData.label
                iconName: modelData.icon
                onClicked: { menu.close(); backend.addStep(modelData.id) }
            }
        }
    }
}
