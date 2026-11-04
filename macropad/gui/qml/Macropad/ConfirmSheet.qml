import QtQuick

// A yes/no question. kind of the confirm button: "accent" or "destructive".
Sheet {
    id: root
    property string confirmText: "OK"
    property string confirmKind: "accent"
    signal confirmed()
    preferredWidth: 400
    onOpened: okBtn.forceActiveFocus()
    actions: [
        Btn { text: "Cancel"; onClicked: root.close() },
        Btn { id: okBtn; kind: root.confirmKind; text: root.confirmText; onClicked: { root.close(); root.confirmed() } }
    ]
}
