import QtQuick
import QtQuick.Layouts
import QtQuick.Controls as Controls
import org.kde.kirigami as Kirigami

Kirigami.Page {
    id: page
    title: "Zbiór pytań"

    ColumnLayout {
        anchors.fill: parent
        anchors.margins: Kirigami.Units.largeSpacing
        spacing: Kirigami.Units.smallSpacing

        Controls.Label {
            text: bridge.exams.length + " testów"
            color: Kirigami.Theme.disabledTextColor
        }
        ListView {
            id: list
            Layout.fillWidth: true
            Layout.fillHeight: true
            clip: true
            spacing: Kirigami.Units.smallSpacing
            model: bridge.exams
            delegate: Controls.Frame {
                width: list.width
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
                            text: modelData.title
                            font.bold: true
                        }
                        Controls.Label {
                            text: modelData.questions + " pytań · "
                                + modelData.variants + " wersji · max "
                                + modelData.max_score + " pkt"
                            color: Kirigami.Theme.disabledTextColor
                        }
                    }
                    Controls.Label {
                        visible: modelData.is_retake
                        text: "poprawkowy"
                        color: Kirigami.Theme.neutralTextColor
                    }
                }
            }
        }
    }
}
