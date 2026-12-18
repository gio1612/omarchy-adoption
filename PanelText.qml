import QtQuick
import qs.Commons

// Plain text in the panel's font, at caption size unless told otherwise.
Text {
  required property Tokens tokens

  textFormat: Text.PlainText
  color: tokens.foreground
  font.family: tokens.fontFamily
  font.pixelSize: Style.font.caption
}
