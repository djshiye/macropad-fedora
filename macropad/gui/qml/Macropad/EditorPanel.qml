import QtQuick
import QtQuick.Layouts

// The right-hand side: what the selected key does on the current layer, and the key itself.
ColumnLayout {
    id: root
    readonly property var ed: backend.editor
    signal confirmWrite(bool factoryDefault)
    spacing: Theme.gap

    Card {
        Layout.fillWidth: true
        implicitHeight: actionCol.implicitHeight + padTop + padBottom
        ColumnLayout {
            id: actionCol
            width: parent.width
            spacing: 0

            CardHead {
                Layout.fillWidth: true
                icon: root.ed.icon || ""
                accentTile: true
                title: {
                    const p = backend.pad       // follows "Key name" as it is typed
                    for (let i = 0; i < p.length; i++)
                        if (p[i].id === root.ed.id) return p[i].label
                    return root.ed.label || ""
                }
                subtitle: "On layer “" + (root.ed.layerName || "") + "” · " + (root.ed.typeLabel || "")
                Btn {
                    iconName: "play"
                    text: "Test"
                    tip: "Run this action now, as if the key was pressed"
                    iconOnly: false
                    onClicked: backend.test()
                }
            }

            SectionTitle { text: "When pressed" }
            SettingRow {
                Layout.fillWidth: true
                divider: false
                title: "Action"
                Select {
                    implicitWidth: 230
                    model: root.ed.types || []
                    currentId: root.ed.type || ""
                    onPicked: (id) => backend.setType(id)
                }
            }

            ColumnLayout {
                Layout.fillWidth: true
                spacing: 14

                ActionFields {
                    visible: (root.ed.type || "none") !== "sequence"
                    Layout.fillWidth: true
                    type: root.ed.type || "none"
                    action: root.ed.action || ({})
                    layerTargets: root.ed.layerTargets || []
                    onEdit: (field, value) => backend.setField(field, value)
                }
                StepsEditor {
                    visible: (root.ed.type || "none") === "sequence"
                    Layout.fillWidth: true
                    steps: root.ed.steps || []
                    stepTypes: root.ed.stepTypes || []
                    layerTargets: root.ed.layerTargets || []
                    openStep: root.ed.openStep !== undefined ? root.ed.openStep : -1
                }
                Labeled {
                    visible: !!root.ed.hasName
                    Layout.fillWidth: true
                    label: "Short name (optional)"
                    Field {
                        id: shortNameField
                        Layout.fillWidth: true
                        text: root.ed.action && root.ed.action.name ? root.ed.action.name : ""
                        placeholderText: "Shown on the key, e.g. “Copy”"
                        onTextEdited: backend.setField("name", text)
                        Connections {
                            target: root
                            function onEdChanged() {
                                shortNameField.text = root.ed.action && root.ed.action.name ? root.ed.action.name : ""
                            }
                        }
                    }
                }
                Rectangle {      // .inline-hint: inherited from the base layer
                    visible: !!(root.ed.inherit && root.ed.inherit.show)
                    Layout.fillWidth: true
                    implicitHeight: inh.implicitHeight + 20
                    radius: 12
                    color: Theme.alpha(Theme.accent, 0.12)
                    ColumnLayout {
                        id: inh
                        x: 14; y: 10
                        width: parent.width - 28
                        spacing: 2
                        Text { Layout.fillWidth: true; text: root.ed.inherit ? root.ed.inherit.title : ""; wrapMode: Text.WordWrap; font.pixelSize: Theme.fsBody; font.weight: Font.DemiBold; color: Theme.text }
                        Text { Layout.fillWidth: true; text: root.ed.inherit ? root.ed.inherit.subtitle : ""; wrapMode: Text.WordWrap; font.pixelSize: Theme.fsCallout; color: Theme.text2 }
                    }
                }
                ColumnLayout {      // any single step-able action can grow into a chain
                    visible: !!root.ed.canChain
                    Layout.fillWidth: true
                    spacing: 4
                    Rectangle { Layout.fillWidth: true; Layout.preferredHeight: 1; color: Theme.hairline; Layout.bottomMargin: 6 }
                    StepTypeButton { text: "Add another step"; stepTypes: root.ed.stepTypes || [] }
                    Text {
                        Layout.fillWidth: true
                        Layout.leftMargin: 4
                        text: "Turns this into a chain: what is set above runs first, then the new step."
                        wrapMode: Text.WordWrap
                        font.pixelSize: Theme.fsCallout
                        color: Theme.text3
                    }
                }
            }
        }
    }

    Card {
        Layout.fillWidth: true
        implicitHeight: keyCol.implicitHeight + padTop + padBottom
        ColumnLayout {
            id: keyCol
            width: parent.width
            spacing: 14
            CardHead { Layout.fillWidth: true; icon: "keyboard"; title: "Key"; subtitle: "Its name here, and what the pad itself sends" }
            Labeled {
                Layout.fillWidth: true
                label: "Key name"
                Field {
                    id: keyNameField
                    Layout.fillWidth: true
                    text: root.ed.label || ""
                    onTextEdited: backend.setLabel(text)
                    Connections {
                        target: root
                        function onEdChanged() {
                            keyNameField.text = root.ed.label || ""
                        }
                    }
                }
            }
            HardwareSection {
                Layout.fillWidth: true
                editor: root.ed
                onConfirmWrite: (f) => root.confirmWrite(f)
            }
        }
    }
}
