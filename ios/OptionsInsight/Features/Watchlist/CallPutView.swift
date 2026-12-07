import Charts
import SwiftUI

/// Navigation value for the call/put screen (tickers use plain `String`).
struct CallPutRoute: Hashable {}

@Observable
final class CallPutViewModel {
    var data: CallPutResponse?
    var error: String?

    func load() async {
        do {
            data = try await APIClient.shared.callPut(top: 10)
            error = nil
        } catch is CancellationError {
        } catch {
            self.error = error.localizedDescription
        }
    }
}

// MARK: - Watchlist summary card

/// Compact card at the top of the watchlist: today's call vs put share across all tickers.
struct CallPutSummaryCard: View {
    let data: CallPutResponse

    var body: some View {
        VStack(alignment: .leading, spacing: 8) {
            HStack {
                Text("오늘의 콜 / 풋").font(.system(size: 15, weight: .semibold)).foregroundStyle(Theme.fg)
                Spacer()
                Pill(text: data.total.sentiment.ko, color: data.total.sentiment.color)
            }
            SplitBar(callPct: data.total.callPct, height: 22)
            HStack {
                Text("콜 \(data.total.callVolume.formatted())").foregroundStyle(Theme.bull)
                Spacer()
                Text("PCR \(data.total.pcrVolume.map { String(format: "%.2f", $0) } ?? "—")").foregroundStyle(Theme.muted)
                Spacer()
                Text("풋 \(data.total.putVolume.formatted())").foregroundStyle(Theme.bear)
            }
            .font(.num(11))
        }
        .padding(.vertical, 4)
        .accessibilityElement(children: .combine)
        .accessibilityLabel("오늘의 콜 풋 비중. 콜 \(Fmt.pct(data.total.callPct, digits: 1, sign: false)), 풋 \(Fmt.pct(data.total.putPct, digits: 1, sign: false))")
    }
}

// MARK: - Detail screen

struct CallPutView: View {
    @State private var vm = CallPutViewModel()
    @State private var side: OptionType = .call
    @State private var scope: String = "전체"

    var body: some View {
        ScrollView {
            VStack(spacing: 12) {
                if let error = vm.error {
                    ErrorBanner(message: error) { Task { await vm.load() } }
                }
                if let d = vm.data {
                    overallCard(d)
                    perTickerCard(d)
                    popularCard(d)
                    Text(d.note).font(.system(size: 11)).foregroundStyle(Theme.muted)
                        .frame(maxWidth: .infinity, alignment: .leading)
                    Disclaimer()
                } else if vm.error == nil {
                    LoadingCard(height: 220)
                    LoadingCard(height: 320)
                }
            }
            .padding(.horizontal, 16)
            .padding(.bottom, 24)
        }
        .background(Theme.bg)
        .navigationTitle("콜 · 풋 동향")
        .navigationBarTitleDisplayMode(.inline)
        .refreshable { await vm.load() }
        .task { await vm.load() }
    }

    private func overallCard(_ d: CallPutResponse) -> some View {
        Card {
            VStack(alignment: .leading, spacing: 12) {
                HStack {
                    Text("관심종목 전체 · \(Fmt.shortDate(d.sessionDate))")
                        .font(.system(size: 13, weight: .semibold)).foregroundStyle(Theme.fgSoft)
                    Spacer()
                    if !d.marketOpen { Pill(text: "직전 거래일", color: Theme.muted) }
                    SourcePill(source: d.source)
                }
                HStack(spacing: 16) {
                    Donut(callPct: d.total.callPct ?? 50)
                        .frame(width: 120, height: 120)
                    VStack(alignment: .leading, spacing: 10) {
                        LabeledSplit(title: "거래량", callPct: d.total.callPct,
                                     left: d.total.callVolume.formatted(), right: d.total.putVolume.formatted())
                        LabeledSplit(title: "거래대금", callPct: d.total.callPremiumPct,
                                     left: Fmt.compact(d.total.callPremium), right: Fmt.compact(d.total.putPremium))
                    }
                }
                if let ex = d.total.explained {
                    HStack(alignment: .top, spacing: 6) {
                        Pill(text: d.total.sentiment.ko, color: d.total.sentiment.color)
                        Text(ex).font(.system(size: 12)).foregroundStyle(Theme.fgSoft)
                            .fixedSize(horizontal: false, vertical: true)
                    }
                }
                TermLabel(term: "PCR \(d.total.pcrVolume.map { String(format: "%.2f", $0) } ?? "—")",
                          explanation: "풋 거래량 ÷ 콜 거래량. 0.7 이하면 콜 우세(낙관), 1.0 이상이면 풋 우세(방어)로 봅니다.")
            }
        }
    }

    private func perTickerCard(_ d: CallPutResponse) -> some View {
        Card {
            VStack(alignment: .leading, spacing: 10) {
                SectionTitle(title: "종목별 비중", trailing: AnyView(Legend()))
                ForEach(d.tickers) { r in
                    NavigationLink(value: r.ticker) {
                        HStack(spacing: 10) {
                            Text(r.ticker).font(.system(size: 13, weight: .bold)).foregroundStyle(Theme.fg)
                                .frame(width: 48, alignment: .leading)
                            SplitBar(callPct: r.callPct, height: 14, showLabels: false)
                            Text("\(Int((r.callPct ?? 50).rounded()))")
                                .foregroundStyle(Theme.bull)
                                + Text(" / ").foregroundStyle(Theme.muted)
                                + Text("\(100 - Int((r.callPct ?? 50).rounded()))").foregroundStyle(Theme.bear)
                        }
                        .font(.num(12))
                        .contentShape(Rectangle())
                    }
                    .buttonStyle(.plain)
                    .accessibilityLabel("\(r.ticker) 콜 \(Fmt.pct(r.callPct, digits: 0, sign: false)), 풋 \(Fmt.pct(r.putPct, digits: 0, sign: false))")
                }
            }
        }
    }

    private func popularCard(_ d: CallPutResponse) -> some View {
        let scopes = ["전체"] + d.tickers.map(\.ticker)
        let row = d.tickers.first { $0.ticker == scope }
        let items: [PopularContract] = switch (side, row) {
        case (.call, nil): d.popularCalls
        case (.put, nil): d.popularPuts
        case (.call, let r?): r.topCalls
        case (.put, let r?): r.topPuts
        }
        let maxVol = Double(items.map(\.volume).max() ?? 1)
        let tint = side == .call ? Theme.bull : Theme.bear

        return Card {
            VStack(alignment: .leading, spacing: 10) {
                SectionTitle(title: "인기 옵션 계약", trailing: AnyView(
                    Menu {
                        Picker("범위", selection: $scope) { ForEach(scopes, id: \.self) { Text($0) } }
                    } label: {
                        HStack(spacing: 3) {
                            Text(scope == "전체" ? "전체 Top 10" : "\(scope) Top 3")
                            Image(systemName: "chevron.up.chevron.down").font(.system(size: 9))
                        }
                        .font(.system(size: 12, weight: .medium)).foregroundStyle(Theme.accent)
                    }))
                Picker("콜/풋", selection: $side) {
                    Text("인기 콜").tag(OptionType.call)
                    Text("인기 풋").tag(OptionType.put)
                }
                .pickerStyle(.segmented)
                .sensoryFeedback(.selection, trigger: side)

                if items.isEmpty {
                    Text("오늘 거래가 없습니다.").font(.system(size: 12)).foregroundStyle(Theme.muted)
                }
                ForEach(Array(items.enumerated()), id: \.element.id) { i, c in
                    HStack(spacing: 8) {
                        Text("\(i + 1)").font(.num(11)).foregroundStyle(Theme.muted).frame(width: 16)
                        VStack(alignment: .leading, spacing: 2) {
                            HStack(spacing: 5) {
                                if row == nil { Text(c.ticker).font(.system(size: 13, weight: .bold)) }
                                Text("\(Fmt.strike(c.strike))\(c.type == .call ? "C" : "P")")
                                    .font(.num(13, .semibold)).foregroundStyle(tint)
                            }
                            Text("\(Fmt.shortDate(c.expiration)) · \(c.dte)일 · 현재가 대비 \(Fmt.pct(c.moneynessPct, digits: 1))")
                                .font(.num(11)).foregroundStyle(Theme.muted)
                        }
                        Spacer(minLength: 4)
                        VStack(alignment: .trailing, spacing: 2) {
                            Text(c.volume.formatted()).font(.num(13, .semibold))
                            Text(Fmt.compact(c.premium)).font(.num(11)).foregroundStyle(Theme.muted)
                        }
                    }
                    .padding(.horizontal, 8).padding(.vertical, 6)
                    .background(alignment: .leading) {
                        GeometryReader { g in
                            RoundedRectangle(cornerRadius: 6).fill(tint.opacity(0.13))
                                .frame(width: g.size.width * Double(c.volume) / maxVol)
                        }
                    }
                }
                Text("거래량이 많다는 사실만 보여줍니다. 무료 데이터로는 매수/매도 방향을 알 수 없습니다.")
                    .font(.system(size: 11)).foregroundStyle(Theme.muted)
            }
        }
    }
}

// MARK: - Pieces

private struct Donut: View {
    let callPct: Double

    var body: some View {
        let lead = callPct >= 50 ? ("콜", callPct, Theme.bull) : ("풋", 100 - callPct, Theme.bear)
        Chart {
            SectorMark(angle: .value("비중", callPct), innerRadius: .ratio(0.7), angularInset: 1.5)
                .foregroundStyle(Theme.bull)
            SectorMark(angle: .value("비중", 100 - callPct), innerRadius: .ratio(0.7), angularInset: 1.5)
                .foregroundStyle(Theme.bear)
        }
        .chartLegend(.hidden)
        .overlay {
            VStack(spacing: 0) {
                Text(String(format: "%.1f%%", lead.1)).font(.num(18, .semibold)).foregroundStyle(lead.2)
                Text("\(lead.0) 비중").font(.system(size: 10)).foregroundStyle(Theme.muted)
            }
        }
    }
}

private struct SplitBar: View {
    let callPct: Double?
    var height: CGFloat = 18
    var showLabels = true

    var body: some View {
        let c = min(max(callPct ?? 50, 0), 100)
        GeometryReader { g in
            HStack(spacing: 0) {
                Rectangle().fill(Theme.bull.opacity(0.85)).frame(width: g.size.width * c / 100)
                Rectangle().fill(Theme.bear.opacity(0.85))
            }
            .overlay(alignment: .leading) {
                if showLabels && c >= 20 {
                    Text(String(format: "콜 %.1f%%", c)).padding(.leading, 6)
                }
            }
            .overlay(alignment: .trailing) {
                if showLabels && c <= 80 {
                    Text(String(format: "풋 %.1f%%", 100 - c)).padding(.trailing, 6)
                }
            }
            .font(.num(11, .semibold)).foregroundStyle(Theme.bg)
        }
        .frame(height: height)
        .clipShape(RoundedRectangle(cornerRadius: 5))
    }
}

private struct LabeledSplit: View {
    let title: String
    let callPct: Double?
    let left, right: String

    var body: some View {
        VStack(alignment: .leading, spacing: 3) {
            Text(title).font(.system(size: 11)).foregroundStyle(Theme.muted)
            SplitBar(callPct: callPct)
            HStack {
                Text(left)
                Spacer()
                Text(right)
            }
            .font(.num(10)).foregroundStyle(Theme.fgSoft)
        }
    }
}

private struct Legend: View {
    var body: some View {
        HStack(spacing: 8) {
            Label { Text("콜") } icon: { Circle().fill(Theme.bull).frame(width: 7, height: 7) }
            Label { Text("풋") } icon: { Circle().fill(Theme.bear).frame(width: 7, height: 7) }
        }
        .labelStyle(.titleAndIcon)
        .font(.system(size: 11)).foregroundStyle(Theme.muted)
    }
}
