import Charts
import SwiftUI

@Observable
final class TickerDetailViewModel {
    let ticker: String
    var overview: OverviewResponse?
    var history: HistoryResponse?
    var gex: GexResponse?
    var strategies: StrategiesResponse?
    var flow: FlowResponse?
    var signals: SignalsResponse?
    var error: String?

    init(ticker: String) { self.ticker = ticker }

    func load() async {
        // Each section loads independently so a slow chain fetch does not block the header.
        async let a: Void = run { self.overview = try await APIClient.shared.overview(self.ticker) }
        async let b: Void = run { self.history = try await APIClient.shared.history(self.ticker) }
        async let c: Void = run { self.gex = try await APIClient.shared.gex(self.ticker) }
        async let d: Void = run { self.strategies = try await APIClient.shared.strategies(self.ticker) }
        async let e: Void = run { self.flow = try await APIClient.shared.flow(self.ticker) }
        async let f: Void = run { self.signals = try await APIClient.shared.signals() }
        _ = await (a, b, c, d, e, f)
    }

    private func run(_ work: @MainActor () async throws -> Void) async {
        do { try await work() } catch is CancellationError {} catch {
            self.error = error.localizedDescription
        }
    }
}

struct TickerDetailView: View {
    @State private var vm: TickerDetailViewModel
    @Environment(AppState.self) private var app

    init(ticker: String) { _vm = State(initialValue: TickerDetailViewModel(ticker: ticker)) }

    var body: some View {
        ScrollView {
            LazyVStack(spacing: 12) {
                if let error = vm.error {
                    ErrorBanner(message: error) { vm.error = nil; Task { await vm.load() } }
                }
                if let o = vm.overview { HeaderCard(o: o) } else { LoadingCard(height: 150) }
                if let r = vm.signals, let s = r.tickers.first(where: { $0.ticker == vm.ticker }) {
                    TickerSignalCard(signal: s, record: r.record)
                }
                if let h = vm.history {
                    PriceChartCard(history: h, overview: vm.overview, gex: vm.gex)
                } else { LoadingCard(height: 260) }
                if let g = vm.gex { GexCard(gex: g) } else { LoadingCard(height: 220) }
                if let s = vm.strategies {
                    StrategiesSection(resp: s) { card in
                        app.openInSimulator(ticker: vm.ticker, name: card.nameKo, legs: card.legs)
                    }
                } else { LoadingCard(height: 200) }
                if let f = vm.flow { FlowCard(flow: f) }
                Disclaimer()
            }
            .padding(.horizontal, 14)
            .padding(.bottom, 24)
        }
        .background(Theme.bg)
        .navigationTitle(vm.ticker)
        .navigationBarTitleDisplayMode(.inline)
        .toolbar {
            ToolbarItem(placement: .topBarTrailing) {
                Button {
                    app.simulatorTicker = vm.ticker
                    app.preset = nil
                    app.tab = .simulator
                } label: { Label("시뮬레이터", systemImage: "chart.xyaxis.line") }
            }
        }
        .refreshable { await vm.load() }
        .task { await vm.load() }
    }
}

// MARK: - Header

private struct HeaderCard: View {
    let o: OverviewResponse

    var body: some View {
        Card {
            VStack(alignment: .leading, spacing: 10) {
                HStack(alignment: .firstTextBaseline) {
                    VStack(alignment: .leading, spacing: 2) {
                        Text(o.quote.name).font(.system(size: 13)).foregroundStyle(Theme.muted).lineLimit(1)
                        Text(Fmt.price(o.quote.price)).font(.num(28, .bold))
                    }
                    Spacer()
                    VStack(alignment: .trailing, spacing: 4) {
                        Text("\(String(format: "%+.2f", o.quote.change)) (\(Fmt.pct(o.quote.changePct)))")
                            .font(.num(14, .semibold)).foregroundStyle(signColor(o.quote.changePct))
                        SourcePill(source: o.source)
                    }
                }
                if o.earnings.warning, let msg = o.earnings.warningExplained {
                    Label(msg, systemImage: "exclamationmark.triangle.fill")
                        .font(.system(size: 12))
                        .foregroundStyle(Theme.warn)
                        .padding(10)
                        .frame(maxWidth: .infinity, alignment: .leading)
                        .background(Theme.warn.opacity(0.1), in: RoundedRectangle(cornerRadius: 10))
                }
                let v = o.volatility
                Grid(horizontalSpacing: 10, verticalSpacing: 10) {
                    GridRow {
                        StatTile(label: "IV Rank", explanation: v.explained ?? "현재 내재변동성이 지난 1년 범위 중 어디쯤인지(0~100).",
                                 value: v.ivRank.map { "\(Int($0))" } ?? "—", sub: v.regime.ko, color: v.regime.color)
                        StatTile(label: "ATM IV", explanation: "등가격 옵션의 내재변동성. 시장이 예상하는 연간 변동폭입니다.",
                                 value: Fmt.decPct(v.atmIv), sub: "HV30 \(Fmt.decPct(v.hv30))")
                        StatTile(label: "PCR", explanation: "풋/콜 거래량 비율. 1보다 크면 하락 대비(풋) 수요가 많다는 뜻입니다.",
                                 value: o.putCall.pcrVolume.map { String(format: "%.2f", $0) } ?? "—",
                                 sub: o.putCall.sentiment.ko, color: o.putCall.sentiment.color)
                    }
                    GridRow {
                        StatTile(label: "감마 국면", explanation: o.gexLevels.regimeExplained,
                                 value: o.gexLevels.regime == .positive ? "양(+)" : "음(−)",
                                 sub: Fmt.compact(o.gexLevels.netGex),
                                 color: o.gexLevels.regime == .positive ? Theme.bull : Theme.bear)
                        StatTile(label: "뉴스 심리", explanation: "최근 48시간 뉴스의 AI 감성 점수 평균입니다.",
                                 value: o.newsSentiment.label.ko, sub: "\(o.newsSentiment.count)건",
                                 color: o.newsSentiment.label.color)
                        StatTile(label: "실적", explanation: "다음 실적 발표일. 7일 이내면 IV 급락(IV crush) 위험이 있습니다.",
                                 value: o.earnings.daysUntil.map { "D-\($0)" } ?? "—",
                                 sub: o.earnings.date.map(Fmt.shortDate),
                                 color: o.earnings.warning ? Theme.warn : Theme.fg)
                    }
                }
            }
        }
    }
}

// MARK: - Price chart with GEX levels and expected move

private struct PriceChartCard: View {
    let history: HistoryResponse
    let overview: OverviewResponse?
    let gex: GexResponse?

    private struct Pt: Identifiable { let id: Int; let date: Date; let close: Double }
    private static let dayFmt: DateFormatter = {
        let f = DateFormatter(); f.dateFormat = "yyyy-MM-dd"; f.locale = Locale(identifier: "en_US_POSIX"); return f
    }()

    private var points: [Pt] {
        history.bars.suffix(90).enumerated().compactMap { i, b in
            Self.dayFmt.date(from: String(b.date.prefix(10))).map { Pt(id: i, date: $0, close: b.close) }
        }
    }

    /// Expected move nearest to 30 days.
    private var move: ExpectedMove? {
        overview?.volatility.expectedMoves.min { abs($0.dte - 30) < abs($1.dte - 30) }
    }

    private var yDomain: ClosedRange<Double> {
        var vals = points.map(\.close)
        if let m = move { vals += [m.lower, m.upper] }
        for l in [gex?.callWall, gex?.putWall, gex?.gammaFlip] { if let l { vals.append(l) } }
        let lo = vals.min() ?? 0, hi = vals.max() ?? 1
        let pad = (hi - lo) * 0.06
        return (lo - pad)...(hi + pad)
    }

    var body: some View {
        Card {
            VStack(alignment: .leading, spacing: 8) {
                SectionTitle(title: "가격 · 감마 레벨")
                let pts = points
                if let first = pts.first, let last = pts.last {
                    Chart {
                        if let m = move {
                            RectangleMark(xStart: .value("s", first.date), xEnd: .value("e", last.date),
                                          yStart: .value("lo", m.lower), yEnd: .value("hi", m.upper))
                                .foregroundStyle(Theme.accent.opacity(0.07))
                        }
                        ForEach(pts) { p in
                            AreaMark(x: .value("날짜", p.date), yStart: .value("min", yDomain.lowerBound), yEnd: .value("종가", p.close))
                                .foregroundStyle(.linearGradient(colors: [Theme.accent.opacity(0.25), .clear], startPoint: .top, endPoint: .bottom))
                            LineMark(x: .value("날짜", p.date), y: .value("종가", p.close))
                                .foregroundStyle(Theme.accent)
                                .lineStyle(StrokeStyle(lineWidth: 1.6))
                        }
                        level(gex?.callWall, "콜월", Theme.bull)
                        level(gex?.putWall, "풋월", Theme.bear)
                        level(gex?.gammaFlip, "감마플립", Theme.warn)
                    }
                    .chartYScale(domain: yDomain)
                    .chartXAxis { AxisMarks(values: .stride(by: .month)) { _ in AxisValueLabel(format: .dateTime.month(.abbreviated)) } }
                    .chartYAxis { AxisMarks(position: .trailing) { AxisGridLine().foregroundStyle(Theme.line); AxisValueLabel() } }
                    .frame(height: 220)
                }
                if let m = move {
                    Text("예상 변동폭(\(m.dte)일): ±\(Fmt.price(m.dollars)) (\(Fmt.pct(m.percent, digits: 1, sign: false))) · \(Fmt.price(m.lower)) ~ \(Fmt.price(m.upper))")
                        .font(.system(size: 11)).foregroundStyle(Theme.fgSoft)
                }
                if let g = gex {
                    HStack(spacing: 12) {
                        TermLabel(term: "콜월 \(g.callWall.map(Fmt.strike) ?? "—")", explanation: g.levelsExplained.callWall)
                        TermLabel(term: "풋월 \(g.putWall.map(Fmt.strike) ?? "—")", explanation: g.levelsExplained.putWall)
                        TermLabel(term: "감마플립 \(g.gammaFlip.map(Fmt.strike) ?? "—")", explanation: g.levelsExplained.gammaFlip)
                    }
                }
            }
        }
    }

    @ChartContentBuilder
    private func level(_ v: Double?, _ name: String, _ color: Color) -> some ChartContent {
        if let v {
            RuleMark(y: .value(name, v))
                .foregroundStyle(color.opacity(0.8))
                .lineStyle(StrokeStyle(lineWidth: 1, dash: [4, 3]))
                .annotation(position: .top, alignment: .leading) {
                    Text("\(name) \(Fmt.strike(v))").font(.system(size: 9, weight: .semibold)).foregroundStyle(color)
                }
        }
    }
}

// MARK: - GEX by strike

private struct GexCard: View {
    let gex: GexResponse

    /// Strikes within ±12% of spot keep the bars readable on a phone.
    private var rows: [GexStrike] {
        gex.strikes.filter { abs($0.strike / gex.spot - 1) <= 0.12 }
    }

    var body: some View {
        Card {
            VStack(alignment: .leading, spacing: 8) {
                SectionTitle(title: "행사가별 감마 노출(GEX)",
                             trailing: AnyView(SourcePill(source: gex.source)))
                Text(gex.regimeExplained).font(.system(size: 11.5)).foregroundStyle(Theme.fgSoft)
                    .fixedSize(horizontal: false, vertical: true)
                Chart {
                    ForEach(rows) { r in
                        BarMark(x: .value("행사가", r.strike), y: .value("GEX", r.netGex))
                            .foregroundStyle(r.netGex >= 0 ? Theme.bull : Theme.bear)
                    }
                    RuleMark(x: .value("현재가", gex.spot))
                        .foregroundStyle(Theme.fg.opacity(0.6))
                        .lineStyle(StrokeStyle(lineWidth: 1, dash: [3, 3]))
                        .annotation(position: .top) {
                            Text("현재 \(Fmt.strike(gex.spot.rounded()))").font(.system(size: 9)).foregroundStyle(Theme.fgSoft)
                        }
                }
                .chartXScale(domain: (rows.map(\.strike).min() ?? 0)...(rows.map(\.strike).max() ?? 1))
                .chartYAxis {
                    AxisMarks(position: .trailing) { v in
                        AxisGridLine().foregroundStyle(Theme.line)
                        AxisValueLabel { if let d = v.as(Double.self) { Text(Fmt.compact(d)) } }
                    }
                }
                .frame(height: 170)
            }
        }
    }
}

// MARK: - Strategies

private struct StrategiesSection: View {
    let resp: StrategiesResponse
    let open: (StrategyCard) -> Void
    @State private var expanded: String?

    var body: some View {
        VStack(alignment: .leading, spacing: 10) {
            HStack {
                Text("AI 추천 전략").font(.system(size: 17, weight: .bold))
                Spacer()
                Pill(text: "전망 \(resp.view.outlook.ko)", color: resp.view.outlook.color)
                Pill(text: "만기 \(Fmt.shortDate(resp.expiration))")
            }
            if resp.earningsWarning, let msg = resp.earnings.warningExplained {
                Text("⚠ \(msg)").font(.system(size: 11.5)).foregroundStyle(Theme.warn)
            }
            ForEach(Array(resp.strategies.prefix(5).enumerated()), id: \.element.id) { i, card in
                StrategyCardView(card: card, rank: i + 1, expanded: expanded == card.key) {
                    withAnimation(.snappy) { expanded = expanded == card.key ? nil : card.key }
                } open: { open(card) }
            }
        }
    }
}

private struct StrategyCardView: View {
    let card: StrategyCard
    let rank: Int
    let expanded: Bool
    let toggle: () -> Void
    let open: () -> Void

    var body: some View {
        Card {
            VStack(alignment: .leading, spacing: 10) {
                Button(action: toggle) {
                    HStack(alignment: .top, spacing: 10) {
                        Text("\(rank)").font(.num(13, .bold)).foregroundStyle(Theme.bg)
                            .frame(width: 22, height: 22).background(Theme.accent, in: Circle())
                        VStack(alignment: .leading, spacing: 3) {
                            Text(card.nameKo).font(.system(size: 15, weight: .semibold)).foregroundStyle(Theme.fg)
                            Text(card.legs.summary).font(.num(11.5)).foregroundStyle(Theme.muted)
                        }
                        Spacer()
                        VStack(alignment: .trailing, spacing: 3) {
                            Text("\(card.score)점").font(.num(15, .bold)).foregroundStyle(Theme.accent)
                            Image(systemName: expanded ? "chevron.up" : "chevron.down").font(.system(size: 10)).foregroundStyle(Theme.muted)
                        }
                    }
                    .contentShape(Rectangle())
                }
                .buttonStyle(.plain)

                Text(card.summaryKo).font(.system(size: 12.5)).foregroundStyle(Theme.fgSoft)
                    .fixedSize(horizontal: false, vertical: true)

                let m = card.metrics
                HStack {
                    StatTile(label: "승률", value: Fmt.decPct(m.probabilityOfProfit, digits: 0),
                             color: m.probabilityOfProfit >= 0.5 ? Theme.bull : Theme.warn)
                    StatTile(label: "최대 이익", value: m.unlimitedProfit ? "무제한" : Fmt.money(m.maxProfit), color: Theme.bull)
                    StatTile(label: "최대 손실", value: m.unlimitedLoss ? "무제한" : Fmt.money(m.maxLoss), color: Theme.bear)
                    StatTile(label: m.costType == .credit ? "받는 돈" : "내는 돈", value: Fmt.money(abs(m.netCost)))
                }

                if expanded {
                    MiniPayoff(curve: card.curve, breakevens: m.breakevens)
                    VStack(alignment: .leading, spacing: 4) {
                        ForEach(card.reasons, id: \.self) { r in
                            Text("• \(r)").font(.system(size: 12)).foregroundStyle(Theme.fgSoft)
                                .fixedSize(horizontal: false, vertical: true)
                        }
                    }
                    VStack(alignment: .leading, spacing: 4) {
                        Text("진입: \(card.scenarios.entry)")
                        Text("청산: \(card.scenarios.exit)")
                    }
                    .font(.system(size: 11.5)).foregroundStyle(Theme.muted)
                    .fixedSize(horizontal: false, vertical: true)
                }

                Button(action: open) {
                    Label("시뮬레이터에서 조정하기", systemImage: "slider.horizontal.3")
                        .font(.system(size: 13, weight: .semibold))
                        .frame(maxWidth: .infinity)
                        .padding(.vertical, 9)
                        .background(Theme.accent.opacity(0.14), in: RoundedRectangle(cornerRadius: 10))
                }
                .buttonStyle(.plain)
                .foregroundStyle(Theme.accent)
            }
        }
    }
}

struct MiniPayoff: View {
    let curve: [CurvePoint]
    let breakevens: [Double]

    var body: some View {
        Chart {
            ForEach(curve, id: \.price) { p in
                AreaMark(x: .value("가격", p.price), y: .value("만기 손익", p.pnlExpiry))
                    .foregroundStyle(p.pnlExpiry >= 0 ? Theme.bull.opacity(0.18) : Theme.bear.opacity(0.18))
                LineMark(x: .value("가격", p.price), y: .value("만기 손익", p.pnlExpiry))
                    .foregroundStyle(Theme.fg)
                    .lineStyle(StrokeStyle(lineWidth: 1.4))
            }
            RuleMark(y: .value("0", 0)).foregroundStyle(Theme.lineStrong)
            ForEach(breakevens, id: \.self) { b in
                RuleMark(x: .value("손익분기", b)).foregroundStyle(Theme.warn.opacity(0.6))
                    .lineStyle(StrokeStyle(lineWidth: 1, dash: [3, 3]))
            }
        }
        .chartXScale(domain: (curve.first?.price ?? 0)...(curve.last?.price ?? 1))
        .chartYAxis { AxisMarks(position: .trailing) { v in
            AxisGridLine().foregroundStyle(Theme.line)
            AxisValueLabel { if let d = v.as(Double.self) { Text(Fmt.money(d)) } }
        } }
        .frame(height: 130)
    }
}

// MARK: - Flow

private struct FlowCard: View {
    let flow: FlowResponse

    var body: some View {
        Card {
            VStack(alignment: .leading, spacing: 10) {
                SectionTitle(title: "비정상 옵션 거래",
                             trailing: AnyView(TermLabel(term: "Vol/OI > 2",
                                                         explanation: "당일 거래량이 미결제약정의 2배를 넘으면 새 포지션이 대량으로 들어왔다는 신호로 봅니다.")))
                if flow.unusual.isEmpty {
                    Text("오늘은 눈에 띄는 대량 거래가 없습니다.").font(.system(size: 12)).foregroundStyle(Theme.muted)
                }
                ForEach(flow.unusual.prefix(6)) { t in
                    VStack(alignment: .leading, spacing: 3) {
                        HStack {
                            Text("\(Fmt.strike(t.strike)) \(t.type == .call ? "콜" : "풋")")
                                .font(.num(13, .semibold)).foregroundStyle(t.type == .call ? Theme.bull : Theme.bear)
                            Text(Fmt.shortDate(t.expiration)).font(.num(11)).foregroundStyle(Theme.muted)
                            Spacer()
                            Text(Fmt.compact(t.premium)).font(.num(13, .semibold))
                            Pill(text: t.volOiRatio.map { String(format: "%.1fx", $0) } ?? "신규", color: Theme.warn)
                        }
                        Text(t.explained).font(.system(size: 11)).foregroundStyle(Theme.fgSoft)
                            .fixedSize(horizontal: false, vertical: true)
                    }
                    if t.id != flow.unusual.prefix(6).last?.id { Divider().overlay(Theme.line) }
                }
            }
        }
    }
}
