// Mirrors /shared/API_SCHEMA.md (v1). JSON keys are snake_case and decoded with
// `.convertFromSnakeCase`, so properties here are the camelCase forms.
// OptionsInsightTests decodes real backend responses into these types to keep them in sync.

import Foundation

// MARK: - Tolerant enums

/// String enums that decode unknown values to a fallback instead of failing the whole response.
nonisolated protocol TolerantEnum: RawRepresentable, Codable, Sendable, CaseIterable where RawValue == String {
    static var fallback: Self { get }
}

nonisolated extension TolerantEnum {
    init(from decoder: Decoder) throws {
        let raw = try decoder.singleValueContainer().decode(String.self)
        self = Self(rawValue: raw) ?? Self.fallback
    }
}

nonisolated enum DataSource: String, TolerantEnum {
    case live, cache, staleCache = "stale_cache", mock, derived
    static let fallback = DataSource.cache
}

nonisolated enum OptionType: String, TolerantEnum { case call, put; static let fallback = OptionType.call }
nonisolated enum LegType: String, TolerantEnum { case call, put, stock; static let fallback = LegType.call }
nonisolated enum Side: String, TolerantEnum { case long, short; static let fallback = Side.long }
nonisolated enum Direction: String, TolerantEnum { case bullish, bearish, neutral; static let fallback = Direction.neutral }
nonisolated enum IvImpact: String, TolerantEnum { case expand, contract, neutral; static let fallback = IvImpact.neutral }
nonisolated enum IvRegime: String, TolerantEnum { case low, normal, high; static let fallback = IvRegime.normal }
nonisolated enum GammaRegime: String, TolerantEnum { case positive, negative; static let fallback = GammaRegime.positive }
nonisolated enum MarkSource: String, TolerantEnum { case mid, last, theoretical; static let fallback = MarkSource.theoretical }
nonisolated enum CostType: String, TolerantEnum { case debit, credit; static let fallback = CostType.debit }
nonisolated enum NewsCategory: String, TolerantEnum { case ticker, macro, filing; static let fallback = NewsCategory.ticker }
nonisolated enum PositionStatus: String, TolerantEnum { case open, closed; static let fallback = PositionStatus.open }

// MARK: - Shared objects

nonisolated struct Greeks: Codable, Hashable, Sendable { let delta, gamma, theta, vega: Double }
nonisolated struct GreeksExplained: Codable, Hashable, Sendable { let delta, gamma, theta, vega: String }

nonisolated struct Earnings: Codable, Hashable, Sendable {
    let date: String?
    let daysUntil: Int?
    let warning: Bool
    let warningExplained: String?
}

nonisolated struct NewsSentiment: Codable, Hashable, Sendable {
    let score: Double?
    let label: Direction
    let count: Int
    let ivExpandSignals: Int
}

nonisolated struct Leg: Codable, Hashable, Sendable {
    var type: LegType
    var side: Side
    var strike: Double?
    var expiration: String?
    var quantity: Int
    var premium: Double?   // per share; nil = let the server fill it from the chain
    var iv: Double?
}

nonisolated struct PutCall: Codable, Hashable, Sendable {
    let callVolume, putVolume, callOi, putOi: Int
    let pcrVolume, pcrOi: Double?
    let sentiment: Direction
}

nonisolated struct CurvePoint: Codable, Hashable, Sendable {
    let price, pnlExpiry, pnlToday: Double
}

nonisolated struct NewsRun: Codable, Hashable, Sendable {
    let startedAt, finishedAt: String?
    let collected, new: Int
    let source: String?
    let status: String?
}

// MARK: - Endpoints

nonisolated struct HealthResponse: Codable, Sendable {
    struct Engines: Codable, Sendable { let ollama, gemini, finbert, keyword: String }
    let status, dataMode: String
    let marketOpen: Bool
    let serverTime: String
    let aiEngines: Engines
    let newsLastRun: NewsRun
    let watchlist: [String]
}

nonisolated struct WatchlistItem: Codable, Hashable, Identifiable, Sendable {
    var id: String { ticker }
    let ticker, name: String
    let price, change, changePct: Double
    let atmIv, ivRank: Double?
    let ivRegime: IvRegime
    let earnings: Earnings
    let newsSentiment: NewsSentiment
    let source: DataSource
    let asOf: String
}
nonisolated struct WatchlistResponse: Codable, Sendable { let items: [WatchlistItem] }

nonisolated struct ExpectedMove: Codable, Hashable, Identifiable, Sendable {
    var id: String { expiration }
    let expiration: String
    let dte: Int
    let iv, dollars, percent, upper, lower: Double
    let explained: String
}

nonisolated struct Volatility: Codable, Hashable, Sendable {
    let atmIv, hv20, hv30, ivHvRatio, ivRank, ivPercentile: Double?
    let ivRankMethod: String
    let regime: IvRegime
    let explained: String?
    let expectedMoves: [ExpectedMove]
}

nonisolated struct LevelsExplained: Codable, Hashable, Sendable { let callWall, putWall, gammaFlip: String }

nonisolated struct GexLevels: Codable, Hashable, Sendable {
    let netGex: Double
    let regime: GammaRegime
    let regimeExplained: String
    let callWall, putWall, gammaFlip: Double?
    let levelsExplained: LevelsExplained
}

nonisolated struct Quote: Codable, Hashable, Sendable {
    let ticker, name: String
    let price, prevClose, change, changePct: Double
    let volume: Int
}

nonisolated struct OverviewResponse: Codable, Sendable {
    let ticker: String
    let quote: Quote
    let marketOpen: Bool
    let earnings: Earnings
    let volatility: Volatility
    let gexLevels: GexLevels
    let putCall: PutCall
    let newsSentiment: NewsSentiment
    let expirations: [String]
    let source: DataSource
    let asOf: String
}

nonisolated struct Bar: Codable, Hashable, Identifiable, Sendable {
    var id: String { date }
    let date: String
    let open, high, low, close: Double
    let volume: Int
}
nonisolated struct HistoryResponse: Codable, Sendable {
    let ticker: String
    let source: DataSource
    let asOf: String
    let bars: [Bar]
}

nonisolated struct ExpirationInfo: Codable, Hashable, Identifiable, Sendable {
    var id: String { date }
    let date: String
    let dte: Int
}
nonisolated struct ExpirationsResponse: Codable, Sendable {
    let ticker: String
    let source: DataSource
    let expirations: [ExpirationInfo]
}

nonisolated struct OptionContract: Codable, Hashable, Identifiable, Sendable {
    var id: String { contractSymbol ?? "\(type.rawValue)\(strike)\(expiration)" }
    let contractSymbol: String?
    let type: OptionType
    let strike: Double
    let expiration: String
    let dte: Int
    let bid, ask, last, mark: Double
    let markSource: MarkSource
    let theoretical: Double
    let volume, openInterest: Int
    let volOiRatio: Double?
    let iv: Double
    let ivSource: String
    let inTheMoney: Bool
    let delta, gamma, theta, vega: Double
}

nonisolated struct ChainResponse: Codable, Sendable {
    let ticker, expiration: String
    let dte: Int
    let spot: Double
    let source: DataSource
    let asOf: String
    let calls, puts: [OptionContract]
}

nonisolated struct GexStrike: Codable, Hashable, Identifiable, Sendable {
    var id: Double { strike }
    let strike, callGex, putGex, netGex: Double
    let callOi, putOi: Int
}

nonisolated struct GexResponse: Codable, Sendable {
    let ticker: String
    let spot: Double
    let expirations: [String]
    let source: DataSource
    let netGex: Double
    let regime: GammaRegime
    let regimeExplained: String
    let callWall, putWall, gammaFlip: Double?
    let levelsExplained: LevelsExplained
    let strikes: [GexStrike]
}

nonisolated struct UnusualTrade: Codable, Hashable, Identifiable, Sendable {
    var id: String { contractSymbol ?? "\(ticker)\(type.rawValue)\(strike)\(expiration)" }
    let ticker: String
    let contractSymbol: String?
    let type: OptionType
    let strike: Double
    let expiration: String
    let dte, volume, openInterest: Int
    let volOiRatio: Double?
    let mark, premium, iv: Double
    let otm: Bool
    let bias: Direction
    let explained: String
}

nonisolated struct PcrPoint: Codable, Hashable, Identifiable, Sendable {
    var id: String { date }
    let date: String
    let pcrVolume, pcrOi: Double?
}

nonisolated struct FlowResponse: Codable, Sendable {
    let ticker: String
    let spot: Double
    let source: DataSource
    let unusual: [UnusualTrade]
    let putCall: PutCall
    let putCallHistory: [PcrPoint]
}

nonisolated struct UnusualFeedResponse: Codable, Sendable {
    struct MarketPutCall: Codable, Sendable {
        let pcrVolume: Double?
        let sentiment: Direction
        let explained: String?
    }
    let items: [UnusualTrade]
    let marketPutCall: MarketPutCall
}

nonisolated struct StrategyMetrics: Codable, Hashable, Sendable {
    let netCost: Double
    let costType: CostType
    let maxProfit, maxLoss: Double?
    let unlimitedProfit, unlimitedLoss: Bool
    let breakevens: [Double]
    let probabilityOfProfit, expectedValue: Double
    let greeks: Greeks
    let greeksExplained: GreeksExplained
    let daysToExpiry: Double
}

nonisolated struct StrategyCard: Codable, Hashable, Identifiable, Sendable {
    struct Meta: Codable, Hashable, Sendable { let collateral: Double? }
    struct Scenarios: Codable, Hashable, Sendable { let entry, exit: String }
    var id: String { key }
    let key, name, nameKo, summaryKo: String
    let score: Int
    let reasons: [String]
    let legs: [Leg]
    let meta: Meta
    let metrics: StrategyMetrics
    let curve: [CurvePoint]
    let scenarios: Scenarios
}

nonisolated struct MarketView: Codable, Hashable, Sendable {
    let trendScore, newsScore, directionScore: Double
    let outlook: Direction
}

nonisolated struct StrategiesResponse: Codable, Sendable {
    let ticker: String
    let spot: Double
    let expiration: String
    let view: MarketView
    let ivRegime: IvRegime
    let ivRank: Double?
    let earnings: Earnings
    let earningsWarning: Bool
    let source: DataSource
    let disclaimer: String
    let strategies: [StrategyCard]
}

nonisolated struct SimulateRequest: Encodable, Sendable {
    let ticker: String
    let legs: [Leg]
    var spot: Double? = nil
    var ivShift: Double = 0
}

nonisolated struct Heatmap: Codable, Hashable, Sendable {
    let prices: [Double]
    let dates: [String]
    let pnl: [[Double]]
}

nonisolated struct SimulateResponse: Codable, Sendable {
    let ticker: String
    let spot, liveSpot, ivShift: Double
    let expiration: String
    let legs: [Leg]
    let netCost: Double
    let costType: CostType
    let maxProfit, maxLoss: Double?
    let unlimitedProfit, unlimitedLoss: Bool
    let breakevens: [Double]
    let probabilityOfProfit, expectedValue: Double
    let greeks: Greeks
    let greeksExplained: GreeksExplained
    let daysToExpiry: Double
    let curve: [CurvePoint]
    let heatmap: Heatmap
}

nonisolated struct Position: Codable, Hashable, Identifiable, Sendable {
    let id: Int
    let ticker, strategyName: String
    let note: String?
    let legs: [Leg]
    let entrySpot, entryCost: Double
    let status: PositionStatus
    let openedAt: String
    let closedAt: String?
    let daysHeld: Double
    let currentSpot: Double?
    let currentValue, unrealizedPnl, pnlPct: Double
    let greeks: Greeks?
    let greeksExplained: GreeksExplained?
    let expired: Bool
}

nonisolated struct PositionsResponse: Codable, Sendable {
    struct Totals: Codable, Sendable { let openCount: Int; let unrealizedPnl, dailyTheta: Double }
    let items: [Position]
    let totals: Totals
}

nonisolated struct PositionCreate: Encodable, Sendable {
    let ticker, strategyName: String
    let legs: [Leg]
    var note: String? = nil
}

nonisolated struct NewsAnalysis: Codable, Hashable, Sendable {
    let direction: Direction
    let ivImpact: IvImpact
    let sentiment: Double
    let impactScore: Int
    let summaryKo: [String]
    let engine: String
}

nonisolated struct NewsItem: Codable, Hashable, Identifiable, Sendable {
    let id: String
    let ticker: String?
    let category: NewsCategory
    let title, link, source, publishedAt, collectedAt: String
    let analysis: NewsAnalysis?
}

nonisolated struct NewsResponse: Codable, Sendable {
    let items: [NewsItem]
    let lastRun: NewsRun
}

// MARK: - Call / put mix (/flow/call-put)

nonisolated struct PopularContract: Codable, Hashable, Identifiable, Sendable {
    var id: String { contractSymbol }
    let ticker, contractSymbol: String
    let type: OptionType
    let strike: Double
    let expiration: String
    let dte, volume, openInterest: Int
    let mark, premium, iv: Double
    let otm: Bool
    let moneynessPct: Double
}

nonisolated struct TickerCallPut: Codable, Hashable, Identifiable, Sendable {
    var id: String { ticker }
    let ticker: String
    let spot: Double
    let callVolume, putVolume: Int
    let callPct, putPct: Double?
    let callPremium, putPremium: Double
    let pcrVolume: Double?
    let sentiment: Direction
    let topCalls, topPuts: [PopularContract]
    let source: DataSource
}

nonisolated struct CallPutTotal: Codable, Hashable, Sendable {
    let callVolume, putVolume: Int
    let callPct, putPct: Double?
    let callPremium, putPremium: Double
    let callPremiumPct: Double?
    let pcrVolume: Double?
    let sentiment: Direction
    let explained: String?
}

/// How far the signals lean to each side (sums to 100). Not a probability of profit.
nonisolated struct CallPutSplit: Codable, Hashable, Sendable {
    let callPct, putPct: Int?
    let verdict: Direction
}
nonisolated struct TradeSignal: Codable, Hashable, Identifiable, Sendable {
    var id: String { key }
    let key, label, detail: String
    let score, weight: Double
    let lean: Direction
}
nonisolated struct TickerSignal: Codable, Hashable, Identifiable, Sendable {
    var id: String { ticker }
    let ticker: String
    let callPct, putPct: Int?
    let verdict: Direction
    let signals: [TradeSignal]
    let chartLean: Direction?
    let earningsWarning: Bool
    let earningsDays: Int?
    let source: DataSource
    var split: CallPutSplit { CallPutSplit(callPct: callPct, putPct: putPct, verdict: verdict) }
}
nonisolated struct SignalRecord: Codable, Hashable, Sendable {
    struct Group: Codable, Hashable, Sendable { let n: Int; let upPct: Double }
    let horizon, n: Int
    let baseUpPct: Double?
    let byLean: [String: Group]
}
nonisolated struct SignalsResponse: Codable, Hashable, Sendable {
    let overall: CallPutSplit
    let tickers: [TickerSignal]
    let record: SignalRecord
    let source: DataSource
    let note: String
}

nonisolated struct CallPutResponse: Codable, Hashable, Sendable {
    let sessionDate: String
    let marketOpen: Bool
    let total: CallPutTotal
    let tickers: [TickerCallPut]
    let popularCalls, popularPuts: [PopularContract]
    let note: String
    let source: DataSource
}
