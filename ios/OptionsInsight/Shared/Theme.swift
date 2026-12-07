import SwiftUI

/// Same palette as the web dashboard: emerald = gain, coral = loss, amber = neutral/caution.
nonisolated enum Theme {
    static let bg = Color(hex: 0x080B10)
    static let panel = Color(hex: 0x0E131A)
    static let panel2 = Color(hex: 0x141B24)
    static let line = Color(hex: 0x1E2833)
    static let lineStrong = Color(hex: 0x2A3644)
    static let fg = Color(hex: 0xE8EEF5)
    static let fgSoft = Color(hex: 0xB6C2CF)
    static let muted = Color(hex: 0x7D8B99)
    static let bull = Color(hex: 0x10B981)
    static let bear = Color(hex: 0xFF6B6B)
    static let warn = Color(hex: 0xF5B942)
    static let accent = Color(hex: 0x7AA2FF)
    static let sky = Color(hex: 0x7DD3FC)
}

nonisolated extension Color {
    init(hex: UInt32) {
        self.init(.sRGB,
                  red: Double((hex >> 16) & 0xFF) / 255,
                  green: Double((hex >> 8) & 0xFF) / 255,
                  blue: Double(hex & 0xFF) / 255)
    }
}

extension Font {
    /// Monospaced digits for prices so columns do not jitter while values update.
    static func num(_ size: CGFloat, _ weight: Font.Weight = .regular) -> Font {
        .system(size: size, weight: weight, design: .rounded).monospacedDigit()
    }
}
