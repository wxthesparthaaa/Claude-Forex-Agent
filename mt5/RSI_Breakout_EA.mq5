//+------------------------------------------------------------------+
//| RSI_Breakout_EA.mq5                                               |
//| An independent re-implementation of the two live practice         |
//| strategies, to cross-check the Python backtest engine in          |
//| MetaTrader 5's own Strategy Tester.                                |
//|                                                                    |
//| RSI Breakout : RSI(14) crosses above 70 -> BUY, below 30 -> SELL,  |
//|                signal bar must START 09:30-15:50 New York.        |
//| RSI Open     : RSI 75 / 25, signal bar must START 09:30-09:55 New  |
//|                York, may add to a same-direction position.        |
//|                                                                    |
//| Both: entry at the next bar open (market order), stop 1.5 x ATR14  |
//| from the fill, far take-profit (10 x ATR), exit when RSI of the    |
//| last closed bar is back through 50, or at 15:55 New York, or after |
//| 7 hours. One symbol per chart / test run.                          |
//|                                                                    |
//| NOT COMPILED OR RUN where it was written: compile it in MetaEditor |
//| (F7) and report any error text. All session times are SERVER time. |
//+------------------------------------------------------------------+
#property copyright "Claude Forex Agent research"
#property version   "1.00"
#property description "RSI breakout, 5-minute index CFDs: RSI Breakout and RSI Open presets (see the inputs)."

#include <Trade\Trade.mqh>

input group "Rule"
input ENUM_TIMEFRAMES InpTimeframe      = PERIOD_M5;  // InpTimeframe: chart timeframe
input int             InpRsiPeriod      = 14;  // InpRsiPeriod: RSI period
input double          InpRsiHigh        = 70.0;  // InpRsiHigh: RSI high line (Breakout 70, Open 75)
input double          InpRsiLow         = 30.0;  // InpRsiLow: RSI low line (Breakout 30, Open 25)
input double          InpRsiExit        = 50.0;  // InpRsiExit: exit when RSI is back through this
input int             InpAtrPeriod      = 14;  // InpAtrPeriod: ATR period
input double          InpStopAtr        = 1.5;  // InpStopAtr: stop distance in ATR
input double          InpTargetAtr      = 10.0;  // InpTargetAtr: take-profit in ATR (0 = none)
input bool            InpAddToPosition  = false;  // InpAddToPosition: add in the same direction (Breakout false, Open true)
input int             InpMaxHoldHours   = 7;  // InpMaxHoldHours: safety exit after this many hours

input group "Session, in SERVER time (minutes after midnight)"
input int             InpFirstSignalBarMin = 990;  // InpFirstSignalBarMin: first signal bar, server minutes (990 = 16:30 = 09:30 New York)
input int             InpLastSignalBarMin  = 1370;  // InpLastSignalBarMin: last signal bar (Breakout 1370 = 22:50, Open 1015 = 16:55)
input int             InpExitFromMin       = 1375;  // InpExitFromMin: session exit (1375 = 22:55 server = 15:55 New York)

input group "Size"
input double          InpRiskPercent    = 0.375;  // InpRiskPercent: risk per trade, % of balance (0.375 = the live size)
input double          InpFixedLots      = 0.0;  // InpFixedLots: fixed lots (0 = use the risk percent)

input group "Other"
input long            InpMagic          = 52001;  // InpMagic: magic number (Breakout 52001, Open 52002)
input int             InpMaxSpreadPoints = 0;  // InpMaxSpreadPoints: skip if the spread is wider (0 = no limit)
input bool            InpWriteCsv       = true;  // InpWriteCsv: save the trade list as a CSV

CTrade   g_trade;
int      g_hRsi = INVALID_HANDLE;
int      g_hAtr = INVALID_HANDLE;
datetime g_lastBar = 0;

ulong    g_posId[];
double   g_posRisk[];
int      g_posDir[];
double   g_pendingRisk = 0.0;
int      g_pendingDir  = 0;

int      g_n = 0;
double   g_sumR = 0.0;

//+------------------------------------------------------------------+
int MinuteOfDay(const datetime t)
  {
   MqlDateTime d;
   TimeToStruct(t, d);
   return d.hour * 60 + d.min;
  }

bool IsWeekday(const datetime t)
  {
   MqlDateTime d;
   TimeToStruct(t, d);
   return (d.day_of_week >= 1 && d.day_of_week <= 5);
  }

//+------------------------------------------------------------------+
int OnInit()
  {
   g_hRsi = iRSI(_Symbol, InpTimeframe, InpRsiPeriod, PRICE_CLOSE);
   g_hAtr = iATR(_Symbol, InpTimeframe, InpAtrPeriod);
   if(g_hRsi == INVALID_HANDLE || g_hAtr == INVALID_HANDLE)
     {
      Print("Could not create the RSI / ATR indicator handles.");
      return INIT_FAILED;
     }
   g_trade.SetExpertMagicNumber((ulong)InpMagic);
   g_trade.SetDeviationInPoints(100);
   g_trade.SetTypeFillingBySymbol(_Symbol);
   return INIT_SUCCEEDED;
  }

void OnDeinit(const int reason)
  {
   if(g_hRsi != INVALID_HANDLE) IndicatorRelease(g_hRsi);
   if(g_hAtr != INVALID_HANDLE) IndicatorRelease(g_hAtr);
   PrintFormat("RSI EA finished: %d closed trades, mean R %.3f, total R %.2f", g_n, (g_n > 0 ? g_sumR / g_n : 0.0), g_sumR);
  }

double OnTester()
  {
   return (g_n > 0) ? g_sumR / g_n : 0.0;     // shown as the "custom" result: mean R per trade
  }

//+------------------------------------------------------------------+
void OnTick()
  {
   datetime t[];
   ArraySetAsSeries(t, true);
   if(CopyTime(_Symbol, InpTimeframe, 0, 3, t) < 3)
      return;
   if(t[0] == g_lastBar)
      return;                                  // act once per new bar, at its first tick
   g_lastBar = t[0];

   double rsi[];
   double atr[];
   ArraySetAsSeries(rsi, true);
   ArraySetAsSeries(atr, true);
   if(CopyBuffer(g_hRsi, 0, 1, 2, rsi) < 2) return;   // rsi[0] = the bar that just closed, rsi[1] = the one before
   if(CopyBuffer(g_hAtr, 0, 1, 1, atr) < 1) return;

   ManagePositions(t[0], rsi[0]);
   TryEnter(t, rsi, atr[0]);
  }

//+------------------------------------------------------------------+
int CountPositions()
  {
   int n = 0;
   for(int i = PositionsTotal() - 1; i >= 0; i--)
     {
      ulong ticket = PositionGetTicket(i);
      if(ticket == 0) continue;
      if(PositionGetString(POSITION_SYMBOL) != _Symbol) continue;
      if(PositionGetInteger(POSITION_MAGIC) != InpMagic) continue;
      n++;
     }
   return n;
  }

int ExistingDirection()
  {
   for(int i = PositionsTotal() - 1; i >= 0; i--)
     {
      ulong ticket = PositionGetTicket(i);
      if(ticket == 0) continue;
      if(PositionGetString(POSITION_SYMBOL) != _Symbol) continue;
      if(PositionGetInteger(POSITION_MAGIC) != InpMagic) continue;
      return (PositionGetInteger(POSITION_TYPE) == POSITION_TYPE_BUY) ? 1 : -1;
     }
   return 0;
  }

void ManagePositions(const datetime barNow, const double rsiLast)
  {
   for(int i = PositionsTotal() - 1; i >= 0; i--)
     {
      ulong ticket = PositionGetTicket(i);
      if(ticket == 0) continue;
      if(PositionGetString(POSITION_SYMBOL) != _Symbol) continue;
      if(PositionGetInteger(POSITION_MAGIC) != InpMagic) continue;

      long     type   = PositionGetInteger(POSITION_TYPE);
      datetime opened = (datetime)PositionGetInteger(POSITION_TIME);
      bool     close  = false;

      if(type == POSITION_TYPE_BUY  && rsiLast < InpRsiExit) close = true;   // RSI back under 50 against a long
      if(type == POSITION_TYPE_SELL && rsiLast > InpRsiExit) close = true;   // RSI back over 50 against a short
      if(MinuteOfDay(barNow) >= InpExitFromMin)              close = true;   // session end
      if((long)(barNow - opened) > (long)InpMaxHoldHours * 3600) close = true; // safety net

      if(close)
         g_trade.PositionClose(ticket);
     }
  }

//+------------------------------------------------------------------+
void TryEnter(const datetime &t[], const double &rsi[], const double atr)
  {
   datetime signalBar = t[1];                      // the bar that just closed
   if(!IsWeekday(signalBar)) return;
   int m = MinuteOfDay(signalBar);
   if(m < InpFirstSignalBarMin || m > InpLastSignalBarMin) return;
   if((long)(t[1] - t[2]) > 3 * (long)PeriodSeconds(InpTimeframe)) return;   // a gap before the signal bar
   if(rsi[0] <= 0.0 || rsi[1] <= 0.0 || atr <= 0.0) return;

   int dir = 0;
   if(rsi[1] <= InpRsiHigh && rsi[0] > InpRsiHigh) dir = 1;
   else if(rsi[1] >= InpRsiLow && rsi[0] < InpRsiLow) dir = -1;
   if(dir == 0) return;

   int open = CountPositions();
   if(open > 0 && !InpAddToPosition) return;                // one position per symbol
   if(open > 0 && ExistingDirection() != dir) return;       // never trade against an open position
   if(InpMaxSpreadPoints > 0 && SymbolInfoInteger(_Symbol, SYMBOL_SPREAD) > InpMaxSpreadPoints) return;

   OpenTrade(dir, atr);
  }

bool LotsForRisk(const int dir, const double price, const double sl, double &lots, double &riskMoney)
  {
   double profit = 0.0;
   ENUM_ORDER_TYPE ot = (dir > 0) ? ORDER_TYPE_BUY : ORDER_TYPE_SELL;
   if(!OrderCalcProfit(ot, _Symbol, 1.0, price, sl, profit))
     {
      Print("OrderCalcProfit failed, error ", GetLastError());
      return false;
     }
   double lossPerLot = -profit;                    // money lost per 1.0 lot if the stop is hit
   if(lossPerLot <= 0.0) return false;

   double want = (InpFixedLots > 0.0) ? InpFixedLots
                 : AccountInfoDouble(ACCOUNT_BALANCE) * InpRiskPercent / 100.0 / lossPerLot;
   double step = SymbolInfoDouble(_Symbol, SYMBOL_VOLUME_STEP);
   double vmin = SymbolInfoDouble(_Symbol, SYMBOL_VOLUME_MIN);
   double vmax = SymbolInfoDouble(_Symbol, SYMBOL_VOLUME_MAX);
   if(step <= 0.0) step = 0.01;

   lots = MathFloor(want / step + 1e-9) * step;
   if(lots < vmin) lots = vmin;
   if(lots > vmax) lots = vmax;
   int vd = (int)MathMax(0.0, MathRound(-MathLog10(step)));
   lots = NormalizeDouble(lots, vd);
   riskMoney = lots * lossPerLot;
   return true;
  }

void OpenTrade(const int dir, const double atr)
  {
   double ask   = SymbolInfoDouble(_Symbol, SYMBOL_ASK);
   double bid   = SymbolInfoDouble(_Symbol, SYMBOL_BID);
   double price = (dir > 0) ? ask : bid;
   double dist  = InpStopAtr * atr;
   double sl    = (dir > 0) ? price - dist : price + dist;
   double tp    = 0.0;
   if(InpTargetAtr > 0.0)
      tp = (dir > 0) ? price + InpTargetAtr * atr : price - InpTargetAtr * atr;
   sl = NormalizeDouble(sl, _Digits);
   if(tp > 0.0) tp = NormalizeDouble(tp, _Digits);

   double minDist = (double)SymbolInfoInteger(_Symbol, SYMBOL_TRADE_STOPS_LEVEL) * _Point;
   if(MathAbs(price - sl) < minDist)
     {
      Print("Stop is closer than the broker's minimum distance: signal skipped.");
      return;
     }

   double lots = 0.0, riskMoney = 0.0;
   if(!LotsForRisk(dir, price, sl, lots, riskMoney)) return;

   g_pendingRisk = riskMoney;
   g_pendingDir  = dir;
   bool ok = (dir > 0) ? g_trade.Buy(lots, _Symbol, 0.0, sl, tp, "RSI EA")
                       : g_trade.Sell(lots, _Symbol, 0.0, sl, tp, "RSI EA");
   if(!ok)
      Print("Order failed: ", g_trade.ResultRetcode(), " ", g_trade.ResultRetcodeDescription());
  }

//+------------------------------------------------------------------+
//| Track the money risked at entry so every closed trade can be     |
//| reported in R (profit divided by the risk at entry).             |
//+------------------------------------------------------------------+
int FindPos(const ulong id)
  {
   for(int i = 0; i < ArraySize(g_posId); i++)
      if(g_posId[i] == id) return i;
   return -1;
  }

void LogTrade(const datetime when, const int dir, const double r, const double profit)
  {
   PrintFormat("TRADE,%s,%s,%s,%.3f,%.2f", TimeToString(when, TIME_DATE | TIME_MINUTES), _Symbol, (dir > 0 ? "LONG" : "SHORT"), r, profit);
   if(!InpWriteCsv) return;
   int h = FileOpen("rsi_ea_trades_" + _Symbol + "_" + IntegerToString(InpMagic) + ".csv",
                    FILE_WRITE | FILE_READ | FILE_CSV | FILE_ANSI | FILE_COMMON | FILE_SHARE_READ, ',');
   if(h == INVALID_HANDLE) return;
   FileSeek(h, 0, SEEK_END);
   FileWrite(h, TimeToString(when, TIME_DATE | TIME_MINUTES), _Symbol, (dir > 0 ? "LONG" : "SHORT"), DoubleToString(r, 3), DoubleToString(profit, 2));
   FileClose(h);
  }

void OnTradeTransaction(const MqlTradeTransaction &trans, const MqlTradeRequest &request, const MqlTradeResult &result)
  {
   if(trans.type != TRADE_TRANSACTION_DEAL_ADD) return;
   ulong deal = trans.deal;
   if(!HistoryDealSelect(deal)) return;
   if((long)HistoryDealGetInteger(deal, DEAL_MAGIC) != InpMagic) return;
   if(HistoryDealGetString(deal, DEAL_SYMBOL) != _Symbol) return;

   long  entry = HistoryDealGetInteger(deal, DEAL_ENTRY);
   ulong pid   = (ulong)HistoryDealGetInteger(deal, DEAL_POSITION_ID);

   if(entry == DEAL_ENTRY_IN)
     {
      int k = FindPos(pid);
      if(k < 0)
        {
         int n = ArraySize(g_posId);
         ArrayResize(g_posId, n + 1);
         ArrayResize(g_posRisk, n + 1);
         ArrayResize(g_posDir, n + 1);
         g_posId[n]   = pid;
         g_posRisk[n] = g_pendingRisk;
         g_posDir[n]  = g_pendingDir;
        }
      else
         g_posRisk[k] += g_pendingRisk;               // an add-on to the same (netting) position
      g_pendingRisk = 0.0;
      return;
     }

   if(entry == DEAL_ENTRY_OUT || entry == DEAL_ENTRY_OUT_BY)
     {
      int k = FindPos(pid);
      if(k < 0) return;
      double profit = HistoryDealGetDouble(deal, DEAL_PROFIT) + HistoryDealGetDouble(deal, DEAL_COMMISSION) + HistoryDealGetDouble(deal, DEAL_SWAP);
      double r = (g_posRisk[k] > 0.0) ? profit / g_posRisk[k] : 0.0;
      g_n++;
      g_sumR += r;
      LogTrade((datetime)HistoryDealGetInteger(deal, DEAL_TIME), g_posDir[k], r, profit);
      int last = ArraySize(g_posId) - 1;               // remove the record
      g_posId[k] = g_posId[last]; g_posRisk[k] = g_posRisk[last]; g_posDir[k] = g_posDir[last];
      ArrayResize(g_posId, last); ArrayResize(g_posRisk, last); ArrayResize(g_posDir, last);
     }
  }
//+------------------------------------------------------------------+
