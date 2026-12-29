import Foundation
import SwiftUI

nonisolated enum Fmt {
    private static let usd2: NumberFormatter = {
        let f = NumberFormatter()
        f.numberStyle = .currency
        f.currencyCode = "USD"
        f.locale = Locale(identifier: "en_US")
        f.minimumFractionDigits = 2
        f.maximumFractionDigits = 2
        return f
    }()

    private static let usd0: NumberFormatter = {
        let f = NumberFormatter()
        f.numberStyle = .currency
        f.currencyCode = "USD"
        f.locale = Locale(identifier: "en_US")
        f.maximumFractionDigits = 0
        return f
    }()

    static func price(_ v: Double?) -> String {
        guard let v else { return "—" }
        return usd2.string(from: NSNumber(value: v)) ?? "—"
    }

    /// Whole dollars; `sign` adds an explicit + for gains.
    static func money(_ v: Double?, sign: Bool = false) -> String {
        guard let v else { return "—" }
        let s = usd0.string(from: NSNumber(value: abs(v))) ?? "—"
        if v < -0.5 { return "-" + s }
        return sign && v > 0.5 ? "+" + s : s
    }

    static func compact(_ v: Double) -> String {
        let a = abs(v), sign = v < 0 ? "-" : ""
        switch a {
        case 1e9...: return "\(sign)$\(String(format: "%.1f", a / 1e9))B"
        case 1e6...: return "\(sign)$\(String(format: "%.1f", a / 1e6))M"
        case 1e3...: return "\(sign)$\(String(format: "%.1f", a / 1e3))K"
        default: return "\(sign)$\(Int(a.rounded()))"
        }
    }

    static func pct(_ v: Double?, digits: Int = 2, sign: Bool = true) -> String {
        guard let v else { return "—" }
        return (sign && v > 0 ? "+" : "") + String(format: "%.\(digits)f%%", v)
    }

    /// 0.4802 -> "48.0%"
    static func decPct(_ v: Double?, digits: Int = 1) -> String {
        guard let v else { return "—" }
        return String(format: "%.\(digits)f%%", v * 100)
    }

    static func shortDate(_ iso: String) -> String {
        let parts = iso.prefix(10).split(separator: "-")
        guard parts.count == 3, let m = Int(parts[1]), let d = Int(parts[2]) else { return iso }
        return "\(m)/\(d)"
    }

    static func strike(_ v: Double) -> String {
        v.rounded() == v ? "$\(Int(v))" : String(format: "$%.1f", v)
    }

    // configured once, then only read (ISO8601DateFormatter is thread-safe for reads)
    nonisolated(unsafe) private static let iso: ISO8601DateFormatter = {
        let f = ISO8601DateFormatter()
        f.formatOptions = [.withInternetDateTime, .withFractionalSeconds]
        return f
    }()
    nonisolated(unsafe) private static let isoNoFrac = ISO8601DateFormatter()

    static func date(_ s: String) -> Date? {
        iso.date(from: s) ?? isoNoFrac.date(from: s)
    }

    static func relative(_ s: String, now: Date = .now) -> String {
        guard let d = date(s) else { return "" }
        let m = Int(now.timeIntervalSince(d) / 60)
        if m < 1 { return "방금" }
        if m < 60 { return "\(m)분 전" }
        if m < 1440 { return "\(m / 60)시간 전" }
        return "\(m / 1440)일 전"
    }
}

extension Direction {
    var ko: String { [.bullish: "강세", .bearish: "약세", .neutral: "중립"][self]! }
    var sideKo: String { [.bullish: "콜 우세", .bearish: "풋 우세", .neutral: "비슷함"][self]! }
    var color: Color { [.bullish: Theme.bull, .bearish: Theme.bear, .neutral: Theme.warn][self]! }
}

extension IvRegime {
    var ko: String { [.high: "고IV", .normal: "보통IV", .low: "저IV"][self]! }
    var color: Color { [.high: Theme.warn, .normal: Theme.fgSoft, .low: Theme.sky][self]! }
}

extension IvImpact {
    var ko: String { [.expand: "IV↑ 확대", .contract: "IV↓ 축소", .neutral: "IV 영향 적음"][self]! }
    var color: Color { [.expand: Theme.warn, .contract: Theme.sky, .neutral: Theme.muted][self]! }
}

extension DataSource {
    var ko: String {
        switch self {
        case .live: "실시간"
        case .cache: "캐시"
        case .staleCache: "지연"
        case .mock: "샘플"
        case .derived: "계산"
        }
    }
    var color: Color {
        switch self {
        case .live: Theme.bull
        case .staleCache: Theme.warn
        case .mock: Theme.bear
        default: Theme.muted
        }
    }
}

extension Leg {
    var summary: String {
        if type == .stock { return "주식 \(quantity)주 \(side == .long ? "매수" : "매도")" }
        let k = strike.map { Fmt.strike($0).dropFirst() } ?? "?"
        return "\(side == .long ? "+" : "−")\(quantity) \(k)\(type == .call ? "C" : "P")"
    }
}

extension Array where Element == Leg {
    var summary: String { map(\.summary).joined(separator: " / ") }
}

nonisolated func signColor(_ v: Double?) -> Color {
    guard let v, abs(v) >= 0.005 else { return Theme.muted }
    return v > 0 ? Theme.bull : Theme.bear
}
