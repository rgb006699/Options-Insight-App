import SwiftUI

@Observable
final class WatchlistViewModel {
    var items: [WatchlistItem] = []
    var marketOpen: Bool?
    var callPut: CallPutResponse?
    var signals: SignalsResponse?
    var error: String?
    var loading = false

    func load() async {
        loading = true
        defer { loading = false }
        do {
            async let list = APIClient.shared.watchlist()
            async let health = APIClient.shared.health()
            async let mix = APIClient.shared.callPut(top: 10)
            async let sig = APIClient.shared.signals()
            items = try await list.items
            marketOpen = try? await health.marketOpen
            if let m = try? await mix { callPut = m }
            if let s = try? await sig { signals = s }
            error = nil
        } catch is CancellationError {
        } catch {
            self.error = error.localizedDescription
        }
    }
}

struct WatchlistView: View {
    @State private var vm = WatchlistViewModel()

    var body: some View {
        NavigationStack {
            List {
                if let error = vm.error {
                    ErrorBanner(message: error) { Task { await vm.load() } }
                        .listRowBackground(Color.clear)
                }
                if vm.items.isEmpty && vm.loading {
                    ForEach(0..<6, id: \.self) { _ in LoadingCard(height: 64).listRowBackground(Color.clear) }
                }
                if let s = vm.signals {
                    SignalSummaryCard(data: s).listRowBackground(Theme.panel)
                }
                if let cp = vm.callPut {
                    NavigationLink(value: CallPutRoute()) { CallPutSummaryCard(data: cp) }
                        .listRowBackground(Theme.panel)
                }
                ForEach(vm.items) { item in
                    NavigationLink(value: item.ticker) {
                        WatchlistRow(item: item, signal: vm.signals?.tickers.first { $0.ticker == item.ticker })
                    }
                    .listRowBackground(Theme.panel)
                }
                if !vm.items.isEmpty {
                    Disclaimer().listRowBackground(Color.clear)
                }
            }
            .listStyle(.insetGrouped)
            .scrollContentBackground(.hidden)
            .background(Theme.bg)
            .navigationTitle("관심종목")
            .navigationDestination(for: String.self) { TickerDetailView(ticker: $0) }
            .navigationDestination(for: CallPutRoute.self) { _ in CallPutView() }
            .toolbar {
                ToolbarItem(placement: .topBarLeading) {
                    if let open = vm.marketOpen {
                        Pill(text: open ? "● 정규장" : "장 마감", color: open ? Theme.bull : Theme.muted)
                    }
                }
                ToolbarItem(placement: .topBarTrailing) { SettingsButton() }
            }
            .refreshable { await vm.load() }
            .task {
                // auto-refresh every 60 s while the tab is visible
                while !Task.isCancelled {
                    await vm.load()
                    try? await Task.sleep(for: .seconds(60))
                }
            }
        }
    }
}

struct WatchlistRow: View {
    let item: WatchlistItem
    var signal: TickerSignal?

    var body: some View {
        VStack(alignment: .leading, spacing: 6) {
            HStack(alignment: .firstTextBaseline) {
                Text(item.ticker).font(.system(size: 17, weight: .bold))
                Text(item.name).font(.system(size: 12)).foregroundStyle(Theme.muted).lineLimit(1)
                Spacer()
                Text(Fmt.price(item.price)).font(.num(16, .semibold))
            }
            HStack(spacing: 4) {
                Pill(text: "\(item.ivRegime.ko)\(item.ivRank.map { " \(Int($0))" } ?? "")", color: item.ivRegime.color)
                Pill(text: "뉴스 \(item.newsSentiment.label.ko)", color: item.newsSentiment.label.color)
                if let d = item.earnings.daysUntil {
                    Pill(text: "\(item.earnings.warning ? "⚠ " : "")실적 D-\(d)",
                         color: item.earnings.warning ? Theme.warn : Theme.muted)
                }
                Spacer(minLength: 4)
                Text(Fmt.pct(item.changePct)).font(.num(13, .semibold)).foregroundStyle(signColor(item.changePct))
            }
            if let s = signal { MiniSplit(split: s.split) }
        }
        .padding(.vertical, 4)
        .accessibilityElement(children: .combine)
    }
}
