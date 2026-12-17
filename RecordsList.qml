import QtQuick
import qs.Commons
import qs.Commons as Commons
import qs.Ui

// All-time personal bests, one card each. `cards` is [{icon, label, value,
// day}] from StatsFormat.recordCards: an empty array hides the list.
Column {
  id: root

  property var cards: []
  property color foreground: Commons.Color.foreground
  property string fontFamily: Style.font.family

  spacing: Style.spacing.md
  visible: !!cards && cards.length > 0

  Repeater {
    model: root.cards

    BorderSurface {
      id: card
      required property var modelData

      width: root.width
      height: Math.max(Style.spacing.controlHeight, labels.implicitHeight + Style.spacing.xxl)
      radius: Style.cornerRadius
      color: Style.normalFill
      borderSpec: Border.none()

      Text {
        id: icon
        anchors.left: parent.left
        anchors.leftMargin: Style.spacing.lg
        anchors.verticalCenter: parent.verticalCenter
        width: Style.font.icon * 1.5
        horizontalAlignment: Text.AlignHCenter
        textFormat: Text.PlainText
        text: card.modelData.icon
        color: Commons.Color.accent
        font.family: root.fontFamily
        font.pixelSize: Style.font.icon
      }

      Text {
        id: value
        anchors.right: parent.right
        anchors.rightMargin: Style.spacing.lg
        anchors.verticalCenter: parent.verticalCenter
        textFormat: Text.PlainText
        text: card.modelData.value
        color: Commons.Color.accent
        font.bold: true
        font.family: root.fontFamily
        font.pixelSize: Style.font.body
      }

      Column {
        id: labels
        anchors.left: icon.right
        anchors.leftMargin: Style.spacing.md
        anchors.right: value.left
        anchors.rightMargin: Style.spacing.lg
        anchors.verticalCenter: parent.verticalCenter
        spacing: 0

        Text {
          width: parent.width
          textFormat: Text.PlainText
          text: card.modelData.label
          color: root.foreground
          font.family: root.fontFamily
          font.pixelSize: Style.font.bodySmall
          elide: Text.ElideRight
        }

        Text {
          width: parent.width
          textFormat: Text.PlainText
          text: card.modelData.day
          color: Qt.darker(root.foreground, 1.5)
          font.family: root.fontFamily
          font.pixelSize: Style.font.caption
          elide: Text.ElideRight
        }
      }
    }
  }
}
