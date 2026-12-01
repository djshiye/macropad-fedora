import QtQuick
import QtQuick.Layouts

// The chain-of-steps list: numbered rows that open to edit, reorder or remove a step.
ColumnLayout {
    id: root
    property var steps: []
    property var stepTypes: []
    property var layerTargets: []
    property int openStep: -1
    spacing: 8

    Text {
        Layout.fillWidth: true
        text: "Steps run from top to bottom. Put a Wait after opening something if the next step types into it."
        wrapMode: Text.WordWrap
        font.pixelSize: Theme.fsCallout
        color: Theme.text2
        lineHeight: 1.25
    }

    Repeater {
        model: root.steps
        delegate: Rectangle {
            id: row
            required property int index
            required property var modelData
            readonly property bool open: root.openStep === index
            Layout.fillWidth: true
            implicitHeight: col.implicitHeight
            radius: 14
            color: Theme.fill
            border.width: 1
            border.color: row.open ? Theme.hairlineStrong : "transparent"
            clip: true
            Behavior on implicitHeight { NumberAnimation { duration: Theme.tMed; easing.type: Easing.BezierSpline; easing.bezierCurve: Theme.easeOut } }

            ColumnLayout {
                id: col
                width: parent.width
                spacing: 0
                MouseArea {
                    id: headerArea
                    Layout.fillWidth: true
                    Layout.preferredHeight: 52
                    cursorShape: Qt.PointingHandCursor
                    onClicked: {
                        headerArea.forceActiveFocus()
                        root.openStep = row.open ? -1 : row.index
                        backend.setOpenStep(root.openStep)
                    }
                    RowLayout {
                        anchors.fill: parent
                        anchors.leftMargin: 12
                        anchors.rightMargin: 12
                        spacing: 12
                        Rectangle {
                            Layout.preferredWidth: 26; Layout.preferredHeight: 26
                            radius: 13
                            color: Theme.alpha(Theme.accent, 0.16)
                            Text {
                                anchors.centerIn: parent
                                text: row.index + 1
                                font.pixelSize: Theme.fsCallout
                                font.weight: Font.Bold
                                color: Theme.accentText
                            }
                        }
                        Icon { name: row.modelData.icon; size: 17; color: Theme.text2 }
                        ColumnLayout {
                            Layout.fillWidth: true
                            Layout.minimumWidth: 0
                            spacing: 1
                            Text {
                                Layout.fillWidth: true
                                text: row.modelData.title
                                elide: Text.ElideRight
                                font.pixelSize: Theme.fsBody
                                font.weight: Font.DemiBold
                                color: Theme.text
                            }
                            Text {
                                Layout.fillWidth: true
                                text: backend.stepSummary(row.index, backend.revision)
                                elide: Text.ElideRight
                                font.pixelSize: Theme.fsCallout
                                color: Theme.text2
                            }
                        }
                        Icon {
                            name: "chevron"; size: 14; color: Theme.text3
                            rotation: row.open ? 90 : 0
                            Behavior on rotation { NumberAnimation { duration: Theme.tMed; easing.type: Easing.BezierSpline; easing.bezierCurve: Theme.easeOut } }
                        }
                    }
                }
                Loader {
                    Layout.fillWidth: true
                    Layout.leftMargin: 14
                    Layout.rightMargin: 14
                    Layout.bottomMargin: 14
                    active: row.open
                    visible: active
                    sourceComponent: ColumnLayout {
                        spacing: 12
                        Rectangle { Layout.fillWidth: true; Layout.preferredHeight: 1; color: Theme.hairline }
                        ActionFields {
                            Layout.fillWidth: true
                            stepIndex: row.index
                            type: row.modelData.type
                            action: backend.stepAction(row.index, 0)
                            layerTargets: root.layerTargets
                            onEdit: (field, value) => backend.setStepField(row.index, field, value)
                        }
                        RowLayout {
                            id: stepButtons
                            readonly property bool compact: width < 480
                            Layout.fillWidth: true
                            spacing: 6
                            Btn { small: true; kind: "plain"; iconName: "play"; text: "Test"; tip: "Test step"; onClicked: backend.testStep(row.index) }
                            Btn { small: true; kind: "plain"; iconName: "copy"; text: stepButtons.compact ? "" : "Duplicate"; tip: "Duplicate step"; onClicked: backend.duplicateStep(row.index) }
                            Item { Layout.fillWidth: true }
                            Btn { small: true; kind: "plain"; iconName: "arrowUp"; text: stepButtons.compact ? "" : "Move up"; tip: "Move step up"; enabled: row.index > 0; onClicked: backend.moveStep(row.index, -1) }
                            Btn { small: true; kind: "plain"; iconName: "arrowDown"; text: stepButtons.compact ? "" : "Move down"; tip: "Move step down"; enabled: row.index < root.steps.length - 1; onClicked: backend.moveStep(row.index, 1) }
                            Btn { small: true; kind: "danger"; iconName: "trash"; text: "Remove"; tip: "Remove step"; onClicked: backend.removeStep(row.index) }
                        }
                    }
                }
            }
        }
    }

    StepTypeButton {
        text: root.steps.length ? "Add step" : "Add the first step"
        stepTypes: root.stepTypes
    }
}
