import SwiftUI

@Observable
final class NewsViewModel {
    enum Filter: String, CaseIterable, Identifiable {
        case all = "전체", ticker = "종목", macro = "매크로"
        var id: String { rawValue }
        var category: NewsCategory? {
            switch self { case .all: nil; case .ticker: .ticker; case .macro: .macro }
        }
    }

    var filter: Filter = .all
    var tickerFilter: String?
    var items: [NewsItem] = []
    var lastRun: NewsRun?
    var error: String?
    var loading = false
    var refreshing = false

    func load() async {
        loading = true
        defer { loading = false }
        do {
            let r = try await APIClient.shared.news(ticker: tickerFilter, category: filter.category)
            items = r.items
            lastRun = r.lastRun
            error = nil
        } catch is CancellationError {
        } catch {
            self.error = error.localizedDescription
        }
    }

    /// Asks the backend to collect and analyse news now, then reloads.
    func collectNow() async {
        refreshing = true
        defer { refreshing = false }
        do {
            try await APIClient.shared.refreshNews()
            await load()
        } catch is CancellationError {
        } catch {
            self.error = error.localizedDescription
        }
    }
}

struct NewsView: View {
    @State private var vm = NewsViewModel()
    private let tickers = ["SPY", "NVDA", "AAPL", "AMZN", "SPCX", "MSFT", "AMD", "META", "ORCL", "NFLX"]

    var body: some View {
        NavigationStack {
            List {
                Section {
                    Picker("분류", selection: $vm.filter) {
                        ForEach(NewsViewModel.Filter.allCases) { Text($0.rawValue).tag($0) }
                    }
                    .pickerStyle(.segmented)
                    .listRowBackground(Color.clear)
                    .listRowInsets(EdgeInsets(top: 4, leading: 0, bottom: 4, trailing: 0))

                    if vm.filter == .ticker {
                        ScrollView(.horizontal, showsIndicators: false) {
                            HStack(spacing: 6) {
                                chip(nil, "모두")
                                ForEach(tickers, id: \.self) { chip($0, $0) }
                            }
                        }
                        .listRowBackground(Color.clear)
                        .listRowInsets(EdgeInsets())
                    }
                    if let run = vm.lastRun, let finished = run.finishedAt {
                        Text("마지막 수집 \(Fmt.relative(finished)) · \(run.collected)건 확인, 신규 \(run.new)건")
                            .font(.system(size: 11)).foregroundStyle(Theme.muted)
                            .listRowBackground(Color.clear)
                    }
                }
                if let error = vm.error {
                    ErrorBanner(message: error) { Task { await vm.load() } }.listRowBackground(Color.clear)
                }
                if vm.items.isEmpty && !vm.loading && vm.error == nil {
                    ContentUnavailableView("뉴스가 없습니다", systemImage: "newspaper",
                                           description: Text("‘지금 수집’을 눌러 최신 뉴스를 가져오세요."))
                        .listRowBackground(Color.clear)
                }
                ForEach(vm.items) { item in
                    NewsRow(item: item).listRowBackground(Theme.panel)
                }
            }
            .listStyle(.insetGrouped)
            .scrollContentBackground(.hidden)
            .background(Theme.bg)
            .navigationTitle("AI 뉴스 브리핑")
            .toolbar {
                ToolbarItem(placement: .topBarTrailing) {
                    Button {
                        Task { await vm.collectNow() }
                    } label: {
                        if vm.refreshing { ProgressView() } else { Label("지금 수집", systemImage: "arrow.down.circle") }
                    }
                    .disabled(vm.refreshing)
                }
            }
            .refreshable { await vm.load() }
            .task(id: "\(vm.filter.rawValue)-\(vm.tickerFilter ?? "")") { await vm.load() }
        }
    }

    private func chip(_ t: String?, _ label: String) -> some View {
        let on = vm.tickerFilter == t
        return Button(label) { vm.tickerFilter = t }
            .font(.system(size: 12, weight: .semibold))
            .padding(.horizontal, 10).padding(.vertical, 5)
            .background(on ? Theme.accent.opacity(0.2) : Theme.panel2, in: Capsule())
            .foregroundStyle(on ? Theme.accent : Theme.fgSoft)
            .buttonStyle(.plain)
    }
}

struct NewsRow: View {
    let item: NewsItem
    @Environment(\.openURL) private var openURL

    var body: some View {
        Button {
            if let url = URL(string: item.link) { openURL(url) }
        } label: {
            VStack(alignment: .leading, spacing: 7) {
                HStack(spacing: 4) {
                    if let t = item.ticker { Pill(text: t, color: Theme.accent) }
                    else { Pill(text: item.category == .macro ? "매크로" : "공시", color: Theme.sky) }
                    if let a = item.analysis {
                        Pill(text: a.direction.ko, color: a.direction.color)
                        if a.ivImpact != .neutral { Pill(text: a.ivImpact.ko, color: a.ivImpact.color) }
                        Pill(text: "영향 \(a.impactScore)", color: a.impactScore >= 70 ? Theme.warn : a.impactScore >= 40 ? Theme.fgSoft : Theme.muted)
                    }
                    Spacer()
                    Text(Fmt.relative(item.publishedAt)).font(.system(size: 10.5)).foregroundStyle(Theme.muted)
                }
                Text(item.title).font(.system(size: 14, weight: .semibold)).foregroundStyle(Theme.fg)
                    .multilineTextAlignment(.leading)
                if let a = item.analysis, !a.summaryKo.isEmpty {
                    VStack(alignment: .leading, spacing: 3) {
                        ForEach(a.summaryKo, id: \.self) { line in
                            Text("• \(line)").font(.system(size: 12.5)).foregroundStyle(Theme.fgSoft)
                                .multilineTextAlignment(.leading)
                        }
                    }
                }
                HStack {
                    Text(item.source).font(.system(size: 10.5)).foregroundStyle(Theme.muted)
                    Spacer()
                    if let a = item.analysis { Text("AI: \(a.engine)").font(.system(size: 10)).foregroundStyle(Theme.muted) }
                }
            }
            .padding(.vertical, 4)
            .contentShape(Rectangle())
        }
        .buttonStyle(.plain)
    }
}
