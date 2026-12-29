// Mirrors /shared/API_SCHEMA.md (v1). Keep in sync with the backend and the iOS Codable models.

export type DataSource = "live" | "cache" | "stale_cache" | "mock" | "derived";
export type OptionType = "call" | "put";
export type LegType = "call" | "put" | "stock";
export type Side = "long" | "short";
export type Direction = "bullish" | "bearish" | "neutral";
export type IvImpact = "expand" | "contract" | "neutral";
export type IvRegime = "low" | "normal" | "high";
export type GammaRegime = "positive" | "negative";
export type MarkSource = "mid" | "last" | "theoretical";
export type IvSource = "solved_mid" | "provider" | "solved_last" | "smile_fit" | "hv_fallback";
export type CostType = "debit" | "credit";
export type NewsCategory = "ticker" | "macro" | "filing";
export type AiEngine = "ollama" | "gemini" | "finbert" | "keyword";
export type PositionStatus = "open" | "closed";
export type StrategyKey =
  | "long_call" | "long_put" | "bull_call_spread" | "bear_put_spread" | "bull_put_credit_spread"
  | "bear_call_credit_spread" | "iron_condor" | "covered_call" | "cash_secured_put" | "long_straddle";

export interface Greeks { delta: number; gamma: number; theta: number; vega: number }
export interface GreeksExplained { delta: string; gamma: string; theta: string; vega: string }

export interface Earnings {
  date: string | null;
  days_until: number | null;
  warning: boolean;
  warning_explained?: string;
}

export interface NewsSentiment {
  score: number | null;
  label: Direction;
  count: number;
  iv_expand_signals: number;
}

export interface Leg {
  type: LegType;
  side: Side;
  strike: number | null;
  expiration: string | null;
  quantity: number;
  premium: number;
  iv: number | null;
}

/** Leg as sent to /simulate and /positions: premium and iv are filled by the server when omitted. */
export interface LegInput {
  type: LegType;
  side: Side;
  strike?: number | null;
  expiration?: string | null;
  quantity?: number;
  premium?: number | null;
  iv?: number | null;
}

export interface PutCall {
  call_volume: number; put_volume: number; call_oi: number; put_oi: number;
  pcr_volume: number | null; pcr_oi: number | null;
  sentiment: Direction;
}

export interface CurvePoint { price: number; pnl_expiry: number; pnl_today: number }

export interface NewsRun {
  started_at: string | null; finished_at: string | null;
  collected: number; new: number;
  errors: Record<string, number | string>;
  source: "live" | "mock" | null;
  status?: "ok" | "already_running";
}

export interface HealthResponse {
  status: "ok";
  data_mode: "auto" | "live" | "mock";
  market_open: boolean;
  server_time: string;
  ai_engines: { ollama: string; gemini: string; finbert: string; keyword: string };
  news_last_run: NewsRun;
  watchlist: string[];
}

export interface WatchlistItem {
  ticker: string; name: string;
  price: number; change: number; change_pct: number;
  atm_iv: number | null; iv_rank: number | null; iv_regime: IvRegime;
  earnings: Earnings;
  news_sentiment: NewsSentiment;
  source: DataSource; as_of: string;
}
export interface WatchlistResponse { items: WatchlistItem[] }

export interface ExpectedMove {
  expiration: string; dte: number; iv: number;
  dollars: number; percent: number; upper: number; lower: number;
  explained: string;
}

export interface Volatility {
  atm_iv: number | null;
  hv20: number | null; hv30: number | null;
  iv_hv_ratio: number | null;
  iv_rank: number | null;
  iv_percentile: number | null;
  iv_rank_method: "hv_proxy_1y" | "unavailable";
  regime: IvRegime;
  explained: string | null;
  expected_moves: ExpectedMove[];
}

export interface GexLevels {
  net_gex: number;
  regime: GammaRegime; regime_explained: string;
  call_wall: number | null;
  put_wall: number | null;
  gamma_flip: number | null;
  levels_explained: { call_wall: string; put_wall: string; gamma_flip: string };
}

export interface Quote {
  ticker: string; name: string; price: number; prev_close: number; change: number;
  change_pct: number; volume: number;
}

export interface OverviewResponse {
  ticker: string;
  quote: Quote;
  market_open: boolean;
  earnings: Earnings;
  volatility: Volatility;
  gex_levels: GexLevels;
  put_call: PutCall;
  news_sentiment: NewsSentiment;
  expirations: string[];
  source: DataSource; as_of: string;
}

export interface Bar { date: string; open: number; high: number; low: number; close: number; volume: number }
export interface HistoryResponse { ticker: string; source: DataSource; as_of: string; bars: Bar[] }

export interface ExpirationsResponse {
  ticker: string; source: DataSource;
  expirations: { date: string; dte: number }[];
}

export interface OptionContract {
  contract_symbol: string; type: OptionType; strike: number; expiration: string; dte: number;
  bid: number; ask: number; last: number;
  mark: number; mark_source: MarkSource;
  theoretical: number;
  volume: number; open_interest: number;
  vol_oi_ratio: number | null;
  iv: number; iv_source: IvSource;
  in_the_money: boolean;
  delta: number; gamma: number; theta: number; vega: number;
}

export interface ChainResponse {
  ticker: string; expiration: string; dte: number; spot: number;
  source: DataSource; as_of: string;
  calls: OptionContract[]; puts: OptionContract[];
}

export interface GexStrike {
  strike: number; call_gex: number; put_gex: number; net_gex: number; call_oi: number; put_oi: number;
}
export interface GexResponse extends GexLevels {
  ticker: string; spot: number; expirations: string[]; source: DataSource;
  unit: "USD per 1% move";
  strikes: GexStrike[];
}

export interface UnusualTrade {
  ticker: string; contract_symbol: string; type: OptionType; strike: number;
  expiration: string; dte: number;
  volume: number; open_interest: number;
  vol_oi_ratio: number | null;
  mark: number;
  premium: number;
  iv: number; otm: boolean;
  bias: Direction;
  explained: string;
}

export interface FlowResponse {
  ticker: string; spot: number; source: DataSource;
  unusual: UnusualTrade[];
  put_call: PutCall;
  put_call_history: { date: string; pcr_volume: number | null; pcr_oi: number | null }[];
}

export interface UnusualFeedResponse {
  items: UnusualTrade[];
  market_put_call: { pcr_volume: number | null; sentiment: Direction; explained: string | null };
}

export interface LegOdds {
  type: OptionType; side: Side; strike: number;
  itm: number; itm_history: number | null; touch: number;
}

export interface PriceRange { lo95: number; lo68: number; median: number; hi68: number; hi95: number }
export interface ConePoint {
  expiration: string; dte: number; model: "smile" | "flat";
  implied: PriceRange; history: PriceRange | null; earnings_before: boolean;
}
export interface ForecastResponse {
  ticker: string; spot: number; expiration: string; dte: number;
  model: "smile" | "flat"; reprice_error_pct: number | null;
  history_hv30: number | null; history_max_day_pct: number | null;
  cone: ConePoint[];
  bins: { from: number; to: number; implied: number; history: number | null }[];
  strikes: { strike: number; above: number; above_history: number | null; touch: number }[];
  earnings: Earnings; earnings_before_expiry: boolean;
  source: DataSource; as_of: string;
}

export interface HitRate { n: number; hit68: number | null; hit95: number | null }
export interface HistoryModelScore extends HitRate {
  horizon: number; independent_periods: number;
  reliability: { forecast: number; actual: number }[];
  tickers: (HitRate & { ticker: string })[];
}
export interface CalibrationResponse {
  history_model: HistoryModelScore[];
  implied_model: HitRate & { pending: number; days_logged: number; since: string | null };
  from: string; to: string; source: DataSource;
}

export interface StrategyMetrics {
  net_cost: number;
  cost_type: CostType;
  max_profit: number | null;
  max_loss: number | null;
  unlimited_profit: boolean; unlimited_loss: boolean;
  breakevens: number[];
  probability_of_profit: number;
  expected_value: number;
  expected_value_signal: "positive" | "negative" | "none";
  probability_model: "smile" | "flat";
  probability_flat: number;
  probability_history: number | null;
  expected_value_history: number | null;
  leg_odds: LegOdds[];
  greeks: Greeks; greeks_explained: GreeksExplained;
  days_to_expiry: number;
}

export interface StrategyCard {
  key: StrategyKey; name: string; name_ko: string; summary_ko: string;
  score: number;
  reasons: string[];
  legs: Leg[];
  meta: { collateral?: number };
  metrics: StrategyMetrics;
  curve: CurvePoint[];
  scenarios: { entry: string; exit: string };
}

export interface StrategiesResponse {
  ticker: string; spot: number; expiration: string;
  view: { trend_score: number; news_score: number; direction_score: number; outlook: Direction };
  iv_regime: IvRegime; iv_rank: number | null;
  earnings: Earnings; earnings_warning: boolean; earnings_before_expiry: boolean;
  source: DataSource;
  disclaimer: string;
  strategies: StrategyCard[];
}

export interface SimulateRequest {
  ticker: string;
  legs: LegInput[];
  spot?: number;
  iv_shift?: number;
}

export interface SimulateResponse extends StrategyMetrics {
  ticker: string; spot: number; live_spot: number; iv_shift: number;
  expiration: string;
  legs: Leg[];
  earnings_before_expiry: boolean;
  curve: CurvePoint[];
  heatmap: { prices: number[]; dates: string[]; pnl: number[][] };
}

export interface Position {
  id: number;
  ticker: string; strategy_name: string; note: string | null;
  legs: Leg[];
  entry_spot: number;
  entry_cost: number;
  status: PositionStatus;
  opened_at: string; closed_at: string | null;
  days_held: number;
  current_spot: number | null;
  current_value: number;
  unrealized_pnl: number;
  pnl_pct: number;
  greeks: Greeks | null;
  greeks_explained: GreeksExplained | null;
  expired: boolean;
}

export interface PositionsResponse {
  items: Position[];
  totals: { open_count: number; unrealized_pnl: number; daily_theta: number };
}

export interface PositionCreate { ticker: string; strategy_name: string; legs: LegInput[]; note?: string }

export interface NewsAnalysis {
  direction: Direction; iv_impact: IvImpact;
  sentiment: number;
  impact_score: number;
  summary_ko: string[];
  engine: AiEngine;
}

export interface NewsItem {
  id: string;
  ticker: string | null;
  category: NewsCategory;
  title: string;
  link: string;
  source: string;
  published_at: string; collected_at: string;
  analysis: NewsAnalysis | null;
}

export interface NewsResponse { items: NewsItem[]; last_run: NewsRun }

export interface PopularContract {
  ticker: string; contract_symbol: string; type: OptionType; strike: number;
  expiration: string; dte: number; volume: number; open_interest: number;
  mark: number; premium: number; iv: number; otm: boolean;
  moneyness_pct: number;
}

export interface TickerCallPut {
  ticker: string; spot: number;
  call_volume: number; put_volume: number;
  call_pct: number | null; put_pct: number | null;
  call_premium: number; put_premium: number;
  pcr_volume: number | null; sentiment: Direction;
  top_calls: PopularContract[]; top_puts: PopularContract[];
  source: DataSource;
}

/** How far the signals lean to each side (sums to 100). Not a probability of profit. */
export interface CallPutSplit { call_pct: number | null; put_pct: number | null; verdict: Direction }

export interface Signal {
  key: "trend" | "macd" | "rsi" | "volume" | "premium" | "unusual" | "gamma" | "news";
  label: string; score: number; lean: Direction; detail: string; weight: number;
}

export interface TickerSignal extends CallPutSplit {
  ticker: string; signals: Signal[]; chart_lean: Direction | null;
  earnings_warning: boolean; earnings_days: number | null; source: DataSource;
}

export interface SignalsResponse {
  overall: CallPutSplit;
  tickers: TickerSignal[];
  record: {
    horizon: number; n: number; base_up_pct: number | null;
    by_lean: Partial<Record<Direction, { n: number; up_pct: number }>>;
  };
  source: DataSource; note: string;
}

export interface CallPutResponse {
  session_date: string; market_open: boolean;
  total: {
    call_volume: number; put_volume: number; call_pct: number | null; put_pct: number | null;
    call_premium: number; put_premium: number; call_premium_pct: number | null;
    pcr_volume: number | null; sentiment: Direction; explained: string | null;
  };
  tickers: TickerCallPut[];
  popular_calls: PopularContract[];
  popular_puts: PopularContract[];
  note: string; source: DataSource;
}
