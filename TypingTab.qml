import QtQuick
import qs.Commons
import qs.Ui

import "StatsFormat.js" as Fmt

// Typing speed: the window's average against the daily trend, the burst
// counts, and the fastest burst as the record to beat. `view` is
// StatsFormat.statsView(), `spark` StatsFormat.sparkline(), `best`
// StatsFormat.bestBurst() or null.
Column {
  id: root

  required property Tokens tokens
  property var view: null
  property var spark: null
  property var best: null

  readonly property int cardPadX: Style.space(16)
  readonly property int cardPadY: Style.space(14)

  spacing: Style.space(12)

  component CardLabel: PanelText {
    color: root.tokens.dim
    font.letterSpacing: Style.space(1)
  }

  BorderSurface {
    width: parent.width
    height: heroRow.implicitHeight + root.cardPadY + Style.space(10)
    radius: Style.cornerRadius
    color: root.tokens.fill

    Row {
      id: heroRow
      x: root.cardPadX
      y: root.cardPadY
      width: parent.width - 2 * root.cardPadX
      spacing: Style.space(4)

      Column {
        width: Style.space(220)
        spacing: Style.space(2)

        CardLabel {
          tokens: root.tokens
          text: "AVERAGE SPEED"
        }

        Row {
          spacing: Style.space(6)

          PanelText {
            id: wpm
            tokens: root.tokens
            text: root.view.typing.value
            color: root.view.typing.avg === null ? root.tokens.neutral : root.tokens.signal
            font.pixelSize: 2 * Style.font.displayLarge
            font.bold: true
          }

          PanelText {
            anchors.baseline: wpm.baseline
            tokens: root.tokens
            text: "WPM"
            color: root.tokens.secondary
            font.pixelSize: Style.font.body
          }
        }

        PanelText {
          width: parent.width
          tokens: root.tokens
          text: root.view.typing.change.line
          elide: Text.ElideRight
          color: root.tokens.tone(root.view.typing.change.tone)
          font.pixelSize: Style.font.bodySmall
        }

        Item {
          width: 1
          height: Style.space(12)
        }

        PanelText {
          width: parent.width
          tokens: root.tokens
          text: root.spark && root.spark.points.length > 0
            ? "daily average, last " + root.spark.days + " days\n"
              + "low " + Math.round(root.spark.low) + " · high " + Math.round(root.spark.high) + " WPM\n"
              + "dashed = " + root.view.window.span + "'s average"
            : "daily average, last " + (root.spark ? root.spark.days : 0) + " days"
          color: root.tokens.dim
        }
      }

      Sparkline {
        width: heroRow.width - Style.space(220) - heroRow.spacing
        tokens: root.tokens
        chart: root.spark
        average: root.view.typing.avg
      }
    }
  }

  Row {
    id: cells
    width: parent.width
    spacing: Style.space(12)

    Cell {
      label: "BURSTS"
      value: root.view.typing.bursts
    }

    Cell {
      label: "KEYSTROKES IN BURSTS"
      value: root.view.typing.keystrokes
    }

    Cell {
      label: "LAST BURST"
      value: root.view.typing.last
      unit: "WPM"
    }
  }

  component Cell: BorderSurface {
    id: cell
    property string label: ""
    property string value: ""
    property string unit: ""
    width: parent ? (parent.width - 2 * Style.space(12)) / 3 : 0
    height: Style.space(62)
    radius: Style.cornerRadius
    color: root.tokens.fill

    CardLabel {
      x: Style.space(14)
      y: Style.space(12)
      width: parent.width - 2 * x
      elide: Text.ElideRight
      tokens: root.tokens
      text: cell.label
    }

    PanelText {
      id: cellValue
      x: Style.space(14)
      anchors.bottom: parent.bottom
      anchors.bottomMargin: Style.space(10)
      tokens: root.tokens
      text: cell.value
      font.pixelSize: Style.font.heading + Style.space(2)
      font.bold: true
    }

    PanelText {
      anchors.left: cellValue.right
      anchors.leftMargin: Style.space(5)
      anchors.baseline: cellValue.baseline
      tokens: root.tokens
      text: cell.unit
      color: root.tokens.secondary
    }
  }

  BorderSurface {
    width: parent.width
    visible: root.best !== null
    height: bestColumn.implicitHeight + 2 * Style.space(12)
    radius: Style.cornerRadius
    color: root.tokens.fill

    Rectangle {
      width: Style.space(3)
      height: parent.height
      color: root.tokens.caution
    }

    Column {
      id: bestColumn
      x: Style.space(14) + Style.space(3)
      y: Style.space(12)
      width: parent.width - x - Style.space(14)
      spacing: Style.space(8)

      Item {
        width: parent.width
        height: bestLabel.implicitHeight

        Row {
          spacing: Style.space(5)

          PanelText {
            tokens: root.tokens
            text: Fmt.GLYPH.trophy
            color: root.tokens.caution
          }

          CardLabel {
            id: bestLabel
            tokens: root.tokens
            text: "PERSONAL BEST · FASTEST BURST"
          }
        }

        PanelText {
          anchors.right: parent.right
          tokens: root.tokens
          text: "bursts of 50+ keys count"
          color: root.tokens.secondary
        }
      }

      Item {
        width: parent.width
        height: bestValue.implicitHeight

        PanelText {
          id: bestValue
          tokens: root.tokens
          text: root.best ? root.best.value : ""
          font.pixelSize: Style.font.displayLarge
          font.bold: true
        }

        PanelText {
          anchors.left: bestValue.right
          anchors.leftMargin: Style.space(10)
          anchors.baseline: bestValue.baseline
          tokens: root.tokens
          text: root.best ? "WPM · " + root.best.day : ""
          color: root.tokens.secondary
          font.pixelSize: Style.font.bodySmall
        }

        PanelText {
          anchors.right: parent.right
          anchors.baseline: bestValue.baseline
          tokens: root.tokens
          text: root.best ? root.best.share : ""
          color: root.tokens.secondary
          font.pixelSize: Style.font.bodySmall
        }
      }

      SplitBar {
        width: parent.width
        tokens: root.tokens
        frac: root.best ? root.best.avgFrac : 0

        Rectangle {
          visible: !!root.best && root.best.lastFrac >= 0
          x: Math.round(parent.width * (root.best ? root.best.lastFrac : 0)) - width / 2
          y: -Style.space(3)
          width: Style.space(2)
          height: parent.height + Style.space(6)
          color: root.tokens.foreground
        }

        Rectangle {
          x: parent.width - width
          y: -Style.space(3)
          width: Style.space(2)
          height: parent.height + Style.space(6)
          color: root.tokens.caution
        }
      }

      Item {
        width: parent.width
        height: zero.implicitHeight

        PanelText {
          id: zero
          tokens: root.tokens
          text: "0"
          color: root.tokens.secondary
        }

        PanelText {
          anchors.horizontalCenter: parent.horizontalCenter
          tokens: root.tokens
          text: root.best ? root.best.lastText : ""
          color: root.tokens.secondary
        }

        PanelText {
          anchors.right: parent.right
          tokens: root.tokens
          text: root.best ? root.best.value : ""
          color: root.tokens.secondary
        }
      }
    }
  }
}
