import QtQuick
import qs.Commons

// The keyboard share by day since navigation started being counted, a
// dashed 50% guide, and under each day the SUPER+K cheatsheet opens.
// `trend` is StatsFormat.trendView(): {days, title, note}. A day with no
// attributed switches draws a flat stub, so "no data" never reads as 0%.
Column {
  id: root

  required property Tokens tokens
  property var trend: ({ days: [], title: "", note: "" })

  readonly property var days: trend.days
  readonly property real slot: days.length > 0 ? width / days.length : 0
  readonly property int barWidth: Math.max(Style.space(4), Math.min(Style.space(44), slot - Style.space(10)))
  readonly property int plotHeight: Style.space(96)
  readonly property int headroom: Style.space(14)
  readonly property int markerRow: Style.space(24)

  spacing: Style.spacing.lg
  visible: days.length > 0

  Item {
    width: parent.width
    height: title.implicitHeight

    PanelText {
      id: title
      tokens: root.tokens
      text: root.trend.title
      color: root.tokens.dim
      font.letterSpacing: Style.space(1)
    }

    PanelText {
      anchors.right: parent.right
      tokens: root.tokens
      text: root.trend.note
      color: root.tokens.secondary
    }
  }

  Item {
    id: chart
    width: parent.width
    height: root.headroom + root.plotHeight + root.markerRow + dayLabel.implicitHeight

    readonly property real floor: root.headroom + root.plotHeight

    DashedRule {
      width: parent.width
      y: Math.round(root.headroom + root.plotHeight / 2)
      color: Util.alpha(root.tokens.foreground, 0.55)
    }

    PanelText {
      anchors.right: parent.right
      y: Math.round(root.headroom + root.plotHeight / 2) - implicitHeight
      tokens: root.tokens
      text: "50%"
      color: root.tokens.secondary
    }

    Rectangle {
      width: parent.width
      y: chart.floor
      height: Math.max(1, Style.space(1))
      color: Util.alpha(root.tokens.foreground, 0.25)
    }

    Repeater {
      model: root.days

      Item {
        id: dayItem
        required property var modelData
        required property int index

        readonly property bool hasShare: modelData.frac !== null && modelData.frac !== undefined
        readonly property int barHeight: hasShare
          ? Math.max(Style.space(2), Math.round(root.plotHeight * modelData.frac)) : Style.space(2)
        readonly property int opens: modelData.cheatsheet
        readonly property real radiusPx: Math.min(Style.space(9), Style.space(4) + Style.spaceReal(1.6) * opens)

        x: index * root.slot
        width: root.slot
        height: chart.height

        Rectangle {
          x: Math.round((parent.width - root.barWidth) / 2)
          y: chart.floor - dayItem.barHeight
          width: root.barWidth
          height: dayItem.barHeight
          radius: Style.space(2)
          color: !dayItem.hasShare ? Util.alpha(root.tokens.neutral, 0.5)
            : dayItem.modelData.low ? root.tokens.caution : root.tokens.signal
        }

        PanelText {
          anchors.horizontalCenter: parent.horizontalCenter
          y: chart.floor - dayItem.barHeight - implicitHeight - Style.space(2)
          tokens: root.tokens
          text: dayItem.modelData.value
        }

        Rectangle {
          anchors.horizontalCenter: parent.horizontalCenter
          y: Math.round(chart.floor + root.markerRow / 2 - height / 2)
          width: dayItem.opens > 0 ? 2 * dayItem.radiusPx : Style.spaceReal(3.2)
          height: width
          radius: width / 2
          color: dayItem.opens > 0 ? root.tokens.caution : root.tokens.neutral

          PanelText {
            anchors.centerIn: parent
            visible: dayItem.opens > 0
            tokens: root.tokens
            text: String(dayItem.opens)
            color: root.tokens.onFill(root.tokens.caution)
            font.bold: true
          }
        }

        PanelText {
          anchors.horizontalCenter: parent.horizontalCenter
          y: chart.floor + root.markerRow
          tokens: root.tokens
          text: dayItem.modelData.label
          color: root.tokens.secondary
        }
      }
    }

    // Sizes the label row; never shown.
    PanelText {
      id: dayLabel
      visible: false
      tokens: root.tokens
      text: "today"
    }
  }

  Row {
    spacing: Style.space(14)

    PanelText {
      tokens: root.tokens
      text: "dashed line = 50% keyboard"
      color: root.tokens.secondary
    }

    Row {
      spacing: Style.space(4)

      Rectangle {
        anchors.verticalCenter: parent.verticalCenter
        width: Style.space(7)
        height: width
        radius: width / 2
        color: root.tokens.caution
      }

      PanelText {
        tokens: root.tokens
        text: "SUPER+K opens that day"
        color: root.tokens.secondary
      }
    }
  }
}
