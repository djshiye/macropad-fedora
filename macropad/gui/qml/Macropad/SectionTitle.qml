import QtQuick

// .section-title: 12px / 600 / text-2, 18px above and 8px below.
Text {
    font.pixelSize: Theme.fsCallout
    font.weight: Font.DemiBold
    font.letterSpacing: 0.12
    color: Theme.text2
    topPadding: 18
    bottomPadding: 8
}
