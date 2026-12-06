import QtQuick
import QtQuick.Layouts
import QtQuick.Controls as Controls
import org.kde.kirigami as Kirigami

Kirigami.Page {
    id: page
    title: "Ustawienia"

    ColumnLayout {
        anchors.fill: parent
        anchors.margins: Kirigami.Units.largeSpacing
        spacing: Kirigami.Units.smallSpacing

        Controls.Label {
            text: "Prowadzący"
            font.bold: true
        }
        Controls.TextField {
            id: instructor
            Layout.fillWidth: true
            text: bridge.settings.instructor || ""
            placeholderText: "Imię i nazwisko prowadzącego"
        }

        Controls.Label {
            text: "Próg zdawalności (%)"
            font.bold: true
            Layout.topMargin: Kirigami.Units.smallSpacing
        }
        Controls.TextField {
            id: threshold
            Layout.preferredWidth: 180
            text: bridge.settings.pass_threshold !== undefined
                ? String(bridge.settings.pass_threshold) : "50"
            inputMethodHints: Qt.ImhFormattedNumbersOnly
        }

        Controls.Button {
            text: "Zapisz ustawienia"
            Layout.topMargin: Kirigami.Units.smallSpacing
            onClicked: bridge.saveSettings(instructor.text, parseFloat(threshold.text) || 0)
        }

        Controls.Label {
            text: "Dane lokalne"
            font.bold: true
            Layout.topMargin: Kirigami.Units.largeSpacing
        }
        Controls.Label {
            text: bridge.dataDir
            color: Kirigami.Theme.disabledTextColor
            wrapMode: Text.WrapAnywhere
            Layout.fillWidth: true
        }
        Controls.Label {
            text: "Wersja " + bridge.version + " · Kirigami/QML"
            color: Kirigami.Theme.disabledTextColor
            Layout.topMargin: Kirigami.Units.smallSpacing
        }

        Controls.Label {
            visible: bridge.error.length > 0
            text: bridge.error
            color: Kirigami.Theme.negativeTextColor
            wrapMode: Text.WordWrap
            Layout.fillWidth: true
        }

        Item { Layout.fillHeight: true }
    }
}
