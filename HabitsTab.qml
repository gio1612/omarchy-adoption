import QtQuick
import qs.Commons
import qs.Ui

import "StatsFormat.js" as Fmt

// Adopting the keyboard-driven desktop: the keyboard share of window
// switches, app launches by keybind, SUPER+K opens, and the share by day.
// `view` is StatsFormat.statsView(), `trend` StatsFormat.trendView().
Column {
  id: root

  required property Tokens tokens
  property var view: null
  property var trend: ({ days: [], title: "", note: "" })

  readonly property int cardPadX: Style.space(16)
  readonly property int cardPadY: Style.space(14)

  spacing: Style.space(12)

  component CardLabel: PanelText {
    color: root.tokens.dim
    font.letterSpacing: Style.space(1)
  }

  component Record: Row {
    id: record
    required property string text
    visible: text !== ""
    spacing: Style.space(4)

    PanelText {
      tokens: root.tokens
      text: Fmt.GLYPH.trophy
      color: root.tokens.caution
    }

    PanelText {
      tokens: root.tokens
      text: record.text
      color: root.tokens.secondary
    }
  }

  BorderSurface {
    width: parent.width
    height: heroRow.implicitHeight + 2 * root.cardPadY
    radius: Style.cornerRadius
    color: root.tokens.fill

    Row {
      id: heroRow
      x: root.cardPadX
      y: root.cardPadY
      width: parent.width - 2 * root.cardPadX
      spacing: Style.space(12)

      Column {
        width: Style.space(196)
        spacing: Style.space(2)

        CardLabel {
          tokens: root.tokens
          text: "KEYBOARD NAVIGATION"
        }

        Row {
          spacing: Style.space(4)

          PanelText {
            id: heroNumber
            tokens: root.tokens
            text: root.view.nav.value
            color: root.view.nav.pct === null ? root.tokens.neutral : root.tokens.signal
            font.pixelSize: 2 * Style.font.displayLarge
            font.bold: true
          }

          PanelText {
            visible: root.view.nav.pct !== null
            anchors.baseline: heroNumber.baseline
            tokens: root.tokens
            text: "%"
            color: root.tokens.secondary
            font.pixelSize: Style.font.body
          }
        }

        PanelText {
          width: parent.width
          tokens: root.tokens
          text: root.view.nav.change.line
          elide: Text.ElideRight
          color: root.tokens.tone(root.view.nav.change.tone)
          font.pixelSize: Style.font.bodySmall
        }
      }

      Column {
        width: heroRow.width - Style.space(196) - heroRow.spacing
        topPadding: Style.space(16)
        spacing: Style.space(8)

        SplitBar {
          width: parent.width
          height: Style.space(30)
          tokens: root.tokens
          visible: root.view.nav.pct !== null
          frac: (root.view.nav.pct || 0) / 100
          fillText: root.view.nav.keyboard
          restText: root.view.nav.mouse
          halfMark: true
        }

        PanelText {
          width: parent.width
          tokens: root.tokens
          text: root.view.nav.caption
          elide: Text.ElideRight
          color: root.tokens.secondary
        }

        Record {
          text: root.view.nav.record
        }
      }
    }
  }

  Row {
    id: cards
    width: parent.width
    spacing: Style.space(12)
    readonly property real cardWidth: (width - spacing) / 2
    readonly property real cardHeight: Math.max(launchColumn.implicitHeight, cheatColumn.implicitHeight)
                                       + 2 * root.cardPadY

    BorderSurface {
      width: cards.cardWidth
      height: cards.cardHeight
      radius: Style.cornerRadius
      color: root.tokens.fill

      Column {
        id: launchColumn
        x: root.cardPadX
        y: root.cardPadY
        width: parent.width - 2 * root.cardPadX
        spacing: Style.space(6)

        CardLabel {
          tokens: root.tokens
          text: "APP LAUNCHES BY KEYBIND"
        }

        Row {
          spacing: Style.space(8)

          PanelText {
            id: launchValue
            tokens: root.tokens
            text: root.view.launch.value
            color: root.view.launch.pct === null ? root.tokens.neutral : root.tokens.foreground
            font.pixelSize: Style.font.displayLarge
            font.bold: true
          }

          PanelText {
            anchors.baseline: launchValue.baseline
            tokens: root.tokens
            text: root.view.launch.counts
            color: root.tokens.secondary
            font.pixelSize: Style.font.bodySmall
          }
        }

        PanelText {
          width: parent.width
          tokens: root.tokens
          text: root.view.launch.change.line
          elide: Text.ElideRight
          color: root.tokens.tone(root.view.launch.change.tone)
        }

        SplitBar {
          width: parent.width
          tokens: root.tokens
          frac: (root.view.launch.pct || 0) / 100
        }

        Record {
          text: root.view.launch.record
        }
      }
    }

    BorderSurface {
      width: cards.cardWidth
      height: cards.cardHeight
      radius: Style.cornerRadius
      color: root.tokens.fill

      Column {
        id: cheatColumn
        x: root.cardPadX
        y: root.cardPadY
        width: parent.width - 2 * root.cardPadX
        spacing: Style.space(6)

        CardLabel {
          tokens: root.tokens
          text: "SUPER+K CHEATSHEET OPENED"
        }

        Row {
          spacing: Style.space(8)

          PanelText {
            id: cheatValue
            tokens: root.tokens
            text: root.view.cheatsheet.value
            font.pixelSize: Style.font.displayLarge
            font.bold: true
          }

          PanelText {
            anchors.baseline: cheatValue.baseline
            tokens: root.tokens
            text: root.view.cheatsheet.prev
            color: root.tokens.secondary
            font.pixelSize: Style.font.bodySmall
          }
        }

        PanelText {
          width: parent.width
          tokens: root.tokens
          readonly property var change: root.view.cheatsheet.change
          text: change.line + (change.dir !== 0 ? " · fewer is better" : "")
          elide: Text.ElideRight
          color: root.tokens.tone(change.tone)
        }

        PanelText {
          width: parent.width
          tokens: root.tokens
          text: "fewer opens = the binds are sticking"
          elide: Text.ElideRight
          color: root.tokens.dim
        }

        Row {
          spacing: Style.space(5)

          Rectangle {
            anchors.verticalCenter: parent.verticalCenter
            width: Style.space(7)
            height: width
            radius: width / 2
            color: root.tokens.caution
          }

          PanelText {
            tokens: root.tokens
            text: "per day: under the daily bars"
            color: root.tokens.dim
          }
        }
      }
    }
  }

  TrendBars {
    width: parent.width
    tokens: root.tokens
    trend: root.trend
  }
}
