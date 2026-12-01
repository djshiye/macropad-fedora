pragma Singleton
import QtQuick

// Design tokens from audius (audius/ui/css/tokens.css): dark by default with a light theme, the GNOME
// accent colour, and the optional Liquid Glass tokens taking over surfaces, text and accent.
QtObject {
    id: t

    property bool dark: true
    property color gnomeAccent: "#3584e4"
    property bool reduceMotion: false
    property var glass: null                       // backend LiquidGlass
    property Item backdrop: null                   // window content that glass surfaces blur
    readonly property bool glassy: glass !== null && glass.active
    readonly property int glassRev: glass !== null ? glass.revision : 0

    function pick(role, fallback) {
        if (!glassy || glassRev < 0)
            return fallback
        const v = glass.color(dark, role, "")
        return v === "" ? fallback : v
    }
    function alpha(c, a) { return Qt.rgba(c.r, c.g, c.b, a) }
    function mix(a, b, f) { a = Qt.color(a); b = Qt.color(b); return Qt.rgba(a.r + (b.r - a.r) * f, a.g + (b.g - a.g) * f, a.b + (b.b - a.b) * f, a.a + (b.a - a.a) * f) }

    // ------------------------------------------------------------- colour
    readonly property color accent: pick("accent", gnomeAccent)
    readonly property color bg:        pick("bg", dark ? "#0d0f12" : "#f2f2f5")
    readonly property color bgGlow:    alpha(accent, dark ? 0.09 : 0.07)
    readonly property color surface:   pick("surface", dark ? "#16191e" : "#ffffff")      // cards
    readonly property color surface2:  pick("surface2", dark ? "#1e2228" : "#ffffff")     // raised controls, popovers
    readonly property color surface3:  pick("surface3", dark ? "#262b33" : "#f4f4f7")     // hover
    readonly property color sunken:    pick("sunken", dark ? "#0b0d10" : "#e7e7ec")       // tracks, grooves
    readonly property color hairline:  pick("hairline", dark ? Qt.rgba(1, 1, 1, 0.07) : Qt.rgba(0, 0, 0, 0.075))
    readonly property color hairlineStrong: pick("hairlineStrong", dark ? Qt.rgba(1, 1, 1, 0.12) : Qt.rgba(0, 0, 0, 0.12))
    readonly property color fill:   dark ? Qt.rgba(1, 1, 1, 0.06) : Qt.rgba(0, 0, 0, 0.045)
    readonly property color fill2:  dark ? Qt.rgba(1, 1, 1, 0.10) : Qt.rgba(0, 0, 0, 0.075)
    readonly property color fill3:  dark ? Qt.rgba(1, 1, 1, 0.15) : Qt.rgba(0, 0, 0, 0.11)

    readonly property color text:  pick("text", dark ? "#eceff4" : "#1d1d1f")
    readonly property color text2: pick("text2", dark ? "#a3aab5" : "#5c5d66")
    readonly property color text3: pick("text3", dark ? "#7c8490" : "#6e6f78")
    readonly property color accentText: pick("accentText", dark ? mix(accent, "#ffffff", 0.28) : mix(accent, "#000000", 0.12))
    readonly property color accentFg: "#ffffff"
    readonly property color accentHover: mix(accent, "#ffffff", 0.12)

    readonly property color ok:      pick("ok", dark ? "#32d74b" : "#1f8a33")
    readonly property color danger:  pick("danger", dark ? "#ff453a" : "#d70015")
    readonly property color warning: pick("warning", dark ? "#ff9f0a" : "#a85600")

    readonly property color glassFill: dark ? Qt.rgba(30 / 255, 34 / 255, 40 / 255, 0.88) : Qt.rgba(1, 1, 1, 0.9)
    readonly property color scrim: dark ? Qt.rgba(0, 0, 0, 0.42) : Qt.rgba(0, 0, 0, 0.22)
    readonly property real shadowSoft: dark ? 0.28 : 0.07      // 0 14px 34px
    readonly property real shadowTight: dark ? 0.45 : 0.06     // 0 1px 2px
    readonly property real popShadow: dark ? 0.55 : 0.16       // 0 18px 50px

    // keycaps of the pad replica
    readonly property color keyTop: dark ? "#2a2f37" : "#ffffff"
    readonly property color keyBottom: dark ? "#20242b" : "#f1f2f5"
    readonly property color padBody: dark ? "#101317" : "#e4e5ea"
    readonly property color metalHi:   dark ? "#f4f6f8" : "#ffffff"
    readonly property color metalMid:  dark ? "#c4c9d0" : "#d9dde2"
    readonly property color metalLo:   dark ? "#8d939b" : "#a9afb7"
    readonly property color metalEdge: dark ? "#5d636b" : "#8a9098"
    readonly property color groove:    dark ? Qt.rgba(20 / 255, 22 / 255, 26 / 255, 0.75) : Qt.rgba(40 / 255, 44 / 255, 50 / 255, 0.55)

    // ------------------------------------------------------------- metrics
    readonly property int rXs: 6
    readonly property int rSm: 9
    readonly property int rMd: 13
    readonly property int rLg: glassy && glassRev >= 0 ? glass.number(dark, "radius", 20) : 20
    readonly property int rXl: 26
    readonly property int cardRadius: rLg
    readonly property int gap: 18
    readonly property int padTop: 18
    readonly property int padX: 20
    readonly property int padBottom: 20
    readonly property int titlebar: 52
    readonly property int windowRadius: 15

    // ------------------------------------------------------------- type (Adwaita Sans)
    readonly property int fsDisplay: 28
    readonly property int fsTitle: 15
    readonly property int fsHeadline: 14
    readonly property int fsBody: 13
    readonly property int fsCallout: 12
    readonly property int fsCaption: 11

    // ------------------------------------------------------------- motion
    readonly property int tFast: reduceMotion ? 0 : 140
    readonly property int tMed: reduceMotion ? 0 : 240
    readonly property int tSlow: reduceMotion ? 0 : 420
    readonly property var easeOut: [0.2, 0.8, 0.2, 1, 1, 1]
    readonly property var spring: [0.34, 1.36, 0.64, 1, 1, 1]
}
