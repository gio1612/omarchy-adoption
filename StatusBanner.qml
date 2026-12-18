import QtQuick
import qs.Commons
import qs.Commons as Commons
import qs.Ui

import "StatsFormat.js" as Fmt

// The one message shown instead of numbers, for StatsFormat.panelStatus():
// "offline" (no daemon), "blocked" (no access to /dev/input) or "empty"
// (nothing recorded in the window). Hidden when the status is "ready".
BorderSurface {
  id: root

  property string status: "ready"
  property var inputHealth: null
  property string inSpan: "today"
  property color foreground: Commons.Color.foreground
  property string fontFamily: Style.font.family

  readonly property var content: ({
    offline: {
      icon: Fmt.GLYPH.unplugged,
      title: "Tracker daemon not running",
      detail: "The panel cannot reach the daemon. Run the plugin's setup script once to install "
        + "and start it, or restart the service if it is already installed.",
      command: "scripts/setup.sh",
    },
    blocked: {
      icon: Fmt.GLYPH.alert,
      title: "No input access",
      detail: Fmt.inputWarning(root.inputHealth, Commons.I18n.formatNumber),
      command: "sudo usermod -aG input $USER   # then log out and back in",
    },
    empty: {
      icon: Fmt.GLYPH.hourglass,
      title: "Nothing recorded " + root.inSpan,
      detail: "Type or switch windows and the numbers appear here.",
      command: "",
    },
  })
  readonly property var shown: content[status] || null
  readonly property bool urgent: status === "blocked"
  readonly property int inset: Style.spacing.xl

  visible: shown !== null
  implicitHeight: visible ? column.implicitHeight + 2 * inset : 0
  radius: Style.cornerRadius
  color: urgent ? Util.alpha(Commons.Color.urgent, 0.12) : Style.normalFill
  borderSpec: urgent ? Border.flat(Commons.Color.urgent, Style.space(1)) : Border.none()

  Text {
    id: icon
    x: root.inset
    y: root.inset
    textFormat: Text.PlainText
    text: root.shown ? root.shown.icon : ""
    color: root.urgent ? Commons.Color.urgent : Qt.darker(root.foreground, 1.3)
    font.family: root.fontFamily
    font.pixelSize: Style.font.heading
  }

  Column {
    id: column
    anchors.left: icon.right
    anchors.leftMargin: root.inset
    anchors.right: parent.right
    anchors.rightMargin: root.inset
    y: root.inset
    spacing: Style.spacing.sm

    Text {
      width: parent.width
      textFormat: Text.PlainText
      text: root.shown ? root.shown.title : ""
      wrapMode: Text.WordWrap
      color: root.urgent ? Commons.Color.urgent : root.foreground
      font.family: root.fontFamily
      font.bold: true
      font.pixelSize: Style.font.body
    }

    Text {
      width: parent.width
      textFormat: Text.PlainText
      text: root.shown ? root.shown.detail : ""
      wrapMode: Text.WordWrap
      color: Qt.darker(root.foreground, 1.2)
      font.family: root.fontFamily
      font.pixelSize: Style.font.bodySmall
    }

    Text {
      width: parent.width
      visible: !!root.shown && root.shown.command !== ""
      textFormat: Text.PlainText
      text: root.shown ? root.shown.command : ""
      wrapMode: Text.WrapAnywhere
      color: Qt.darker(root.foreground, 1.1)
      font.family: "monospace"
      font.pixelSize: Style.font.caption
    }
  }
}
