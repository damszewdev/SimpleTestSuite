import QtQuick
import QtQuick.Layouts
import QtQuick.Controls as Controls
import org.kde.kirigami as Kirigami

Kirigami.Page {
    id: page
    title: "Pytania"

    ColumnLayout {
        anchors.fill: parent
        anchors.margins: Kirigami.Units.largeSpacing
        spacing: Kirigami.Units.smallSpacing

        Controls.TextField {
            id: search
            Layout.fillWidth: true
            placeholderText: "Szukaj pytania"
        }
        Controls.Label {
            text: bridge.questions.length + " pytań w bazie"
            color: Kirigami.Theme.disabledTextColor
        }
        ListView {
            id: list
            Layout.fillWidth: true
            Layout.fillHeight: true
            clip: true
            spacing: Kirigami.Units.smallSpacing
            model: bridge.questions
            delegate: Controls.Frame {
                width: list.width
                visible: search.text.length === 0
                    || (modelData.text || "").toLowerCase().indexOf(search.text.toLowerCase()) >= 0
                height: visible ? implicitHeight : 0
                background: Rectangle {
                    color: Kirigami.Theme.alternateBackgroundColor
                    radius: Kirigami.Units.smallSpacing
                }
                RowLayout {
                    anchors.fill: parent
                    anchors.margins: Kirigami.Units.smallSpacing
                    ColumnLayout {
                        Layout.fillWidth: true
                        spacing: 2
                        Controls.Label {
                            Layout.fillWidth: true
                            text: modelData.text
                            wrapMode: Text.WordWrap
                        }
                        Controls.Label {
                            text: (modelData.category || "—")
                                + " · " + ((modelData.tags || []).join(", ") || "bez tematów")
                            color: Kirigami.Theme.disabledTextColor
                            font.pointSize: Kirigami.Theme.smallFont.pointSize
                        }
                    }
                    Controls.Label {
                        text: modelData.points + " pkt"
                        color: Kirigami.Theme.disabledTextColor
                    }
                }
            }
        }
    }
}
