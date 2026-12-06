//+------------------------------------------------------------------+
//| Channel_Breakout_EA.mq5                                           |
//| The user-confirmed channel BREAKOUT rule (2026-12-06), written    |
//| independently of the Python research engine so MetaTrader 5's own |
//| Strategy Tester can cross-check it. Run on a 15-minute chart of   |
//| ONE forex pair per test.                                           |
//|                                                                    |
//| 1 CHANNEL  Two parallel lines fitted to the last 36 COMPLETED     |
//|            4-hour bars (4-hour bars are built from the 15-minute   |
//|            bars on UTC boundaries, like the Python engine). Slope  |
//|            = least-squares slope of the closes; upper/lower line   |
//|            through the highest high / lowest low after removing   |
//|            the slope. Valid only if 1.5-6 ATR(4h) wide and each    |
//|            line has >= 2 separate touch groups (within 10% of the  |
//|            width). The lines are frozen between 4-hour bars.       |
//| 2 BREAK    A 15-minute candle CLOSES outside a line.              |
//| 3 RETRACE  Within 48 hours price comes back AT LEAST HALFWAY from  |
//|            the far end of the break leg toward the broken line    |
//|            (default; a switch selects "touch the line" instead)    |
//|            while no candle has closed back inside.                 |
//| 4 CONFIRM  A candle closes outside again, beyond the most extreme  |
//|            close since the break by at least 0.25 ATR. Enter at    |
//|            the next candle's open, in the direction of the break.  |
//| 5 TARGETS  TP1 = the SECOND support/resistance level on the 15-min |
//|            chart (3-bar fractals, last 1000 bars); TP2 = the       |
//|            SECOND level on the 4-hour chart (2-bar fractals of the |
//|            last 60 bars plus the previous UTC day's high/low).     |
//|            Levels at least 1 ATR from the entry and each other.    |
//| 6 STOP     Just beyond the retracement extreme (+0.25 ATR), never  |
//|            wider than half the distance to TP2, never tighter than |
//|            1 ATR. Half is closed at TP1 and the stop moves to the  |
//|            entry; the rest runs to TP2. Time stop after 96 bars,   |
//|            and everything is closed before the Friday close.       |
//|                                                                    |
//| NOT COMPILED OR RUN where it was written: compile in MetaEditor   |
//| (F7) and report any error text. Server time must be New York + 7. |
//+------------------------------------------------------------------+
#property copyright "Claude Forex Agent research"
#property version   "1.00"
#property description "Channel breakout: break, retracement touch, confirmation, two-part exit (15-minute chart)."

#include <Trade\Trade.mqh>

input group "Channel (4-hour bars on UTC boundaries)"
input int    InpChannelBars   = 36;     // InpChannelBars: 4-hour bars in the channel
input double InpWidthMinAtr   = 1.5;    // InpWidthMinAtr: channel at least this wide (ATR of 4-hour bars)
input double InpWidthMaxAtr   = 6.0;    // InpWidthMaxAtr: and at most this wide
input double InpTouchFrac     = 0.10;   // InpTouchFrac: a bar touches a line within this share of the width

input group "Break, retracement, confirmation (15-minute bars)"
enum RetraceMode { RETRACE_HALFWAY = 0, RETRACE_TOUCH = 1 };
input RetraceMode InpRetraceMode = RETRACE_HALFWAY;   // InpRetraceMode: HALFWAY = back at least half of the break leg (default), TOUCH = a candle touches the broken line
input double InpRebound       = 0.5;    // InpRebound: HALFWAY mode: the share of the break leg price must come back
input int    InpWaitBars      = 192;    // InpWaitBars: retracement and confirmation within 48 hours (192 bars)
input double InpTouchTolAtr   = 0.10;   // InpTouchTolAtr: TOUCH mode: the retracement must come within this many ATR of the line
input double InpConfirmAtr    = 0.25;   // InpConfirmAtr: confirmation beyond the furthest close by this many ATR

input group "Targets and stop"
input double InpMinTpAtr      = 1.0;    // InpMinTpAtr: targets at least this many ATR away
input double InpStopBufAtr    = 0.25;   // InpStopBufAtr: stop beyond the retracement extreme by this many ATR
input double InpMinRiskAtr    = 1.0;    // InpMinRiskAtr: stop never tighter than this many ATR
input int    InpMaxHoldBars   = 96;     // InpMaxHoldBars: time stop in 15-minute bars
input int    InpSmallLookBars = 1000;   // InpSmallLookBars: look-back for 15-minute levels
input int    InpBigLookBars   = 60;     // InpBigLookBars: look-back for 4-hour levels

input group "Server time"
input int    InpServerMinusNewYorkHours = 7;   // InpServerMinusNewYorkHours: server clock = New York + this many hours
input int    InpFridayCloseHour = 23;          // InpFridayCloseHour: close everything from this server hour on Fridays
input int    InpFridayCloseMin  = 45;          // InpFridayCloseMin: and this minute

input group "Size"
input double InpRiskPercent   = 0.5;    // InpRiskPercent: risk per trade, % of balance
input double InpFixedLots     = 0.0;    // InpFixedLots: fixed lots (0 = use the risk percent)

input group "Other"
input long   InpMagic         = 53001;  // InpMagic: magic number
input int    InpMaxSpreadPoints = 0;    // InpMaxSpreadPoints: skip if the spread is wider (0 = no limit)
input bool   InpWriteCsv      = true;   // InpWriteCsv: save the trade list as a CSV in the shared Common\Files folder

#define TFSEC 900
#define H4SEC 14400
#define HIST_BARS 1500

CTrade   g_trade;
MqlRates g_r[];
int      g_n = 0;
double   g_atr[];
datetime g_lastBar = 0;

double   g_h4Start[];
double   g_h4O[], g_h4H[], g_h4L[], g_h4C[];
int      g_h4N = 0;
double   g_h4Built = -1.0;
bool     g_chValid[];
double   g_chU[], g_chL[], g_chS[];

int      g_sigDir = 0;
int      g_sigRetest = -1;
double   g_sigTp1 = 0.0, g_sigTp2 = 0.0;

bool     g_have = false;
int      g_dir = 0;
double   g_tp1 = 0.0, g_tp2 = 0.0;
bool     g_tp1Done = false;
datetime g_entryBar = 0, g_openTime = 0;
double   g_riskMoney = 0.0, g_openedVol = 0.0, g_closedVol = 0.0, g_profit = 0.0;
double   g_pendRisk = 0.0, g_pendTp1 = 0.0, g_pendTp2 = 0.0;
int      g_pendDir = 0;
datetime g_pendBar = 0;

int      g_trN = 0;
double   g_sumR = 0.0;

//+------------------------------------------------------------------+
//| time helpers: server time -> UTC (server = New York + N hours)   |
//+------------------------------------------------------------------+
bool IsNyDst(const datetime nyLocal)
  {
   MqlDateTime d;
   TimeToStruct(nyLocal, d);
   MqlDateTime a;
   a.year = d.year; a.mon = 3; a.day = 1; a.hour = 0; a.min = 0; a.sec = 0;
   MqlDateTime ta;
   TimeToStruct(StructToTime(a), ta);
   int secondSundayMarch = 1 + (7 - ta.day_of_week) % 7 + 7;
   MqlDateTime s;
   s.year = d.year; s.mon = 3; s.day = secondSundayMarch; s.hour = 2; s.min = 0; s.sec = 0;
   MqlDateTime b;
   b.year = d.year; b.mon = 11; b.day = 1; b.hour = 0; b.min = 0; b.sec = 0;
   MqlDateTime tb;
   TimeToStruct(StructToTime(b), tb);
   int firstSundayNov = 1 + (7 - tb.day_of_week) % 7;
   MqlDateTime e;
   e.year = d.year; e.mon = 11; e.day = firstSundayNov; e.hour = 2; e.min = 0; e.sec = 0;
   return (nyLocal >= StructToTime(s) && nyLocal < StructToTime(e));
  }

double ServerToUtc(const datetime ts)
  {
   datetime ny = ts - (datetime)(InpServerMinusNewYorkHours * 3600);
   return (double)(ny + (IsNyDst(ny) ? 4 * 3600 : 5 * 3600));
  }

//+------------------------------------------------------------------+
int OnInit()
  {
   g_trade.SetExpertMagicNumber((ulong)InpMagic);
   g_trade.SetDeviationInPoints(100);
   g_trade.SetTypeFillingBySymbol(_Symbol);
   ArraySetAsSeries(g_r, false);
   return INIT_SUCCEEDED;
  }

void OnDeinit(const int reason)
  {
   PrintFormat("Channel EA finished: %d closed trades, mean R %.3f, total R %.2f", g_trN, (g_trN > 0 ? g_sumR / g_trN : 0.0), g_sumR);
  }

double OnTester()
  {
   return (g_trN > 0) ? g_sumR / g_trN : 0.0;
  }

//+------------------------------------------------------------------+
//| data: 15-minute bars, ATR(14), 4-hour bars, channels             |
//+------------------------------------------------------------------+
bool LoadRates()
  {
   ArraySetAsSeries(g_r, false);
   int got = CopyRates(_Symbol, PERIOD_M15, 0, HIST_BARS, g_r);
   if(got < 400) return false;
   g_n = got;
   ArrayResize(g_atr, g_n);
   double tr[];
   ArrayResize(tr, g_n);
   for(int i = 0; i < g_n; i++)
     {
      double pc = (i > 0) ? g_r[i - 1].close : g_r[0].close;
      double v = g_r[i].high - g_r[i].low;
      v = MathMax(v, MathAbs(g_r[i].high - pc));
      v = MathMax(v, MathAbs(g_r[i].low - pc));
      tr[i] = v;
      g_atr[i] = 0.0;
     }
   double sum = 0.0;
   for(int i = 0; i < g_n; i++)
     {
      sum += tr[i];
      if(i >= 14) sum -= tr[i - 14];
      if(i >= 13) g_atr[i] = sum / 14.0;
     }
   return true;
  }

void BuildH4()
  {
   g_h4N = 0;
   double curBin = -1.0;
   ArrayResize(g_h4Start, 0); ArrayResize(g_h4O, 0); ArrayResize(g_h4H, 0); ArrayResize(g_h4L, 0); ArrayResize(g_h4C, 0);
   for(int i = 0; i < g_n - 1; i++)           // closed 15-minute bars only
     {
      double u = ServerToUtc(g_r[i].time);
      double b = MathFloor(u / H4SEC) * H4SEC;
      if(b != curBin)
        {
         g_h4N++;
         ArrayResize(g_h4Start, g_h4N); ArrayResize(g_h4O, g_h4N); ArrayResize(g_h4H, g_h4N); ArrayResize(g_h4L, g_h4N); ArrayResize(g_h4C, g_h4N);
         int k = g_h4N - 1;
         g_h4Start[k] = b; g_h4O[k] = g_r[i].open; g_h4H[k] = g_r[i].high; g_h4L[k] = g_r[i].low; g_h4C[k] = g_r[i].close;
         curBin = b;
        }
      else
        {
         int k = g_h4N - 1;
         if(g_r[i].high > g_h4H[k]) g_h4H[k] = g_r[i].high;
         if(g_r[i].low < g_h4L[k]) g_h4L[k] = g_r[i].low;
         g_h4C[k] = g_r[i].close;
        }
     }
  }

void BuildChannels()
  {
   ArrayResize(g_chValid, g_h4N); ArrayResize(g_chU, g_h4N); ArrayResize(g_chL, g_h4N); ArrayResize(g_chS, g_h4N);
   double tr[];
   ArrayResize(tr, g_h4N);
   for(int i = 0; i < g_h4N; i++)
     {
      g_chValid[i] = false; g_chU[i] = 0.0; g_chL[i] = 0.0; g_chS[i] = 0.0;
      double pc = (i > 0) ? g_h4C[i - 1] : g_h4C[0];
      double v = g_h4H[i] - g_h4L[i];
      v = MathMax(v, MathAbs(g_h4H[i] - pc));
      v = MathMax(v, MathAbs(g_h4L[i] - pc));
      tr[i] = v;
     }
   int N = InpChannelBars;
   for(int j = N - 1; j < g_h4N; j++)
     {
      if(j < 13) continue;
      double a = 0.0;
      for(int q = j - 13; q <= j; q++) a += tr[q];
      a /= 14.0;
      int i0 = j - N + 1;
      double meanC = 0.0;
      for(int i = 0; i < N; i++) meanC += g_h4C[i0 + i];
      meanC /= N;
      double meanI = (N - 1) / 2.0, num = 0.0, den = 0.0;
      for(int i = 0; i < N; i++)
        {
         num += (g_h4C[i0 + i] - meanC) * (i - meanI);
         den += (i - meanI) * (i - meanI);
        }
      double s = num / den;
      double U = -DBL_MAX, L = DBL_MAX;
      for(int i = 0; i < N; i++)
        {
         double ru = g_h4H[i0 + i] - s * i;
         double rl = g_h4L[i0 + i] - s * i;
         if(ru > U) U = ru;
         if(rl < L) L = rl;
        }
      double W = U - L;
      int cu = 0, cl = 0;
      bool pu = false, pl = false;
      for(int i = 0; i < N; i++)
        {
         bool nu = (g_h4H[i0 + i] - s * i) >= U - InpTouchFrac * W;
         bool nl = (g_h4L[i0 + i] - s * i) <= L + InpTouchFrac * W;
         if(nu && !pu) cu++;
         if(nl && !pl) cl++;
         pu = nu; pl = nl;
        }
      g_chValid[j] = (W >= InpWidthMinAtr * a && W <= InpWidthMaxAtr * a && cu >= 2 && cl >= 2);
      g_chU[j] = U; g_chL[j] = L; g_chS[j] = s;
     }
  }

int H4IndexFor(const double utc)
  {
   for(int i = g_h4N - 1; i >= 0; i--)
      if(g_h4Start[i] + H4SEC <= utc) return i;
   return -1;
  }

//+------------------------------------------------------------------+
//| support / resistance levels and the two-nearest picker           |
//+------------------------------------------------------------------+
void SmallLevels(const int m, const int d, double &cand[], int &nc)
  {
   nc = 0;
   ArrayResize(cand, 0);
   int lo = MathMax(m - InpSmallLookBars, 3);
   for(int i = lo; i < m - 3; i++)
     {
      bool ok = false;
      if(d == 1)    // resistance above a long: swing highs
        {
         double pm = MathMax(g_r[i - 1].high, MathMax(g_r[i - 2].high, g_r[i - 3].high));
         double nm = MathMax(g_r[i + 1].high, MathMax(g_r[i + 2].high, g_r[i + 3].high));
         ok = (g_r[i].high > pm && g_r[i].high >= nm);
         if(ok) { nc++; ArrayResize(cand, nc); cand[nc - 1] = g_r[i].high; }
        }
      else          // support below a short: swing lows
        {
         double pm = MathMin(g_r[i - 1].low, MathMin(g_r[i - 2].low, g_r[i - 3].low));
         double nm = MathMin(g_r[i + 1].low, MathMin(g_r[i + 2].low, g_r[i + 3].low));
         ok = (g_r[i].low < pm && g_r[i].low <= nm);
         if(ok) { nc++; ArrayResize(cand, nc); cand[nc - 1] = g_r[i].low; }
        }
     }
  }

void BigLevels(const int jm, const int d, double &cand[], int &nc)
  {
   nc = 0;
   ArrayResize(cand, 0);
   int lo = MathMax(jm - InpBigLookBars, 2);
   for(int i = lo; i <= jm - 2; i++)
     {
      if(d == 1)
        {
         double pm = MathMax(g_h4H[i - 1], g_h4H[i - 2]);
         double nm = MathMax(g_h4H[i + 1], g_h4H[i + 2]);
         if(g_h4H[i] > pm && g_h4H[i] >= nm) { nc++; ArrayResize(cand, nc); cand[nc - 1] = g_h4H[i]; }
        }
      else
        {
         double pm = MathMin(g_h4L[i - 1], g_h4L[i - 2]);
         double nm = MathMin(g_h4L[i + 1], g_h4L[i + 2]);
         if(g_h4L[i] < pm && g_h4L[i] <= nm) { nc++; ArrayResize(cand, nc); cand[nc - 1] = g_h4L[i]; }
        }
     }
   double day = MathFloor((g_h4Start[jm] + H4SEC) / 86400.0);       // the UTC day in which bar jm completed
   double hiD = -DBL_MAX, loD = DBL_MAX;
   bool any = false;
   for(int i = MathMax(jm - 12, 0); i <= jm; i++)
      if(MathFloor(g_h4Start[i] / 86400.0) == day - 1.0)
        {
         any = true;
         if(g_h4H[i] > hiD) hiD = g_h4H[i];
         if(g_h4L[i] < loD) loD = g_h4L[i];
        }
   if(any)
     {
      nc++; ArrayResize(cand, nc);
      cand[nc - 1] = (d == 1) ? hiD : loD;
     }
  }

// the nearest valid level beyond the entry (below for a short), at least InpMinTpAtr ATR from the entry and from every level already taken; DBL_MAX if none
double PickNear(const double &cand[], const int nc, const double entry, const double a, const int d, const double &taken[], const int nt)
  {
   double best = DBL_MAX, bestDist = DBL_MAX;
   for(int i = 0; i < nc; i++)
     {
      double v = cand[i];
      double dist = (d == -1) ? entry - v : v - entry;
      if(dist < InpMinTpAtr * a) continue;
      bool bad = false;
      for(int q = 0; q < nt; q++)
         if(MathAbs(v - taken[q]) < InpMinTpAtr * a) { bad = true; break; }
      if(bad) continue;
      if(dist < bestDist) { bestDist = dist; best = v; }
     }
   return best;
  }

bool TwoLevels(const double &cand[], const int nc, const double entry, const double a, const int d, const double &taken0[], const int nt0, double &second)
  {
   double tk[];
   ArrayResize(tk, nt0 + 2);
   int nt = nt0;
   for(int i = 0; i < nt0; i++) tk[i] = taken0[i];
   double first = PickNear(cand, nc, entry, a, d, tk, nt);
   if(first == DBL_MAX) return false;
   tk[nt] = first; nt++;
   second = PickNear(cand, nc, entry, a, d, tk, nt);
   return (second != DBL_MAX);
  }

//+------------------------------------------------------------------+
//| the signal: replays every break of the last 48 hours             |
//+------------------------------------------------------------------+
bool FindSignal(const int m)
  {
   for(int k = MathMax(2, m - InpWaitBars); k < m; k++)
     {
      double utcK = ServerToUtc(g_r[k].time);
      int j = H4IndexFor(utcK);
      if(j < 0 || !g_chValid[j]) continue;
      double age = utcK - (g_h4Start[j] + H4SEC);
      if(age < 0.0 || age >= H4SEC) continue;
      double x = (InpChannelBars - 1) + (utcK - g_h4Start[j]) / H4SEC;
      double up = g_chU[j] + g_chS[j] * x, lo = g_chL[j] + g_chS[j] * x;
      double step = g_chS[j] * TFSEC / H4SEC;
      double cK = g_r[k].close, cP = g_r[k - 1].close;
      int d = 0;
      if(cK > up && cP <= up - step) d = 1;
      else if(cK < lo && cP >= lo - step) d = -1;
      if(d == 0) continue;

      double line0 = (d == 1) ? g_chU[j] : g_chL[j];
      double sj = g_chS[j], t0 = g_h4Start[j];
      int retest = -1;
      double extClose = cK;
      double extLeg = (d == 1) ? g_r[k].high : g_r[k].low;        // the far end of the break leg: highest high after an upward break, lowest low after a downward one
      for(int q = k + 1; q <= m; q++)
        {
         if(g_r[q].time - g_r[q - 1].time > 3 * TFSEC) break;
         double utcQ = ServerToUtc(g_r[q].time);
         double ln = line0 + sj * ((InpChannelBars - 1) + (utcQ - t0) / H4SEC);
         double a = g_atr[q];
         if(a <= 0.0) break;
         if((d == 1 && g_r[q].close <= ln) || (d == -1 && g_r[q].close >= ln)) break;      // closed back inside: the break failed
         if(d == -1) extLeg = MathMin(extLeg, g_r[q].low); else extLeg = MathMax(extLeg, g_r[q].high);
         if(retest < 0)
           {
            if(InpRetraceMode == RETRACE_TOUCH)
              {
               if((d == -1 && g_r[q].high >= ln - InpTouchTolAtr * a) || (d == 1 && g_r[q].low <= ln + InpTouchTolAtr * a))
                  retest = q;                                                                  // the retracement touched the broken line
              }
            else
              {
               double leg = MathAbs(ln - extLeg);
               bool back = (d == -1 && g_r[q].high >= extLeg + InpRebound * leg) || (d == 1 && g_r[q].low <= extLeg - InpRebound * leg);
               if(leg >= a && back) retest = q;                                                // price came back at least halfway toward the broken line
              }
           }
         else
           {
            double margin = InpConfirmAtr * a;
            if((d == 1 && g_r[q].close > extClose + margin) || (d == -1 && g_r[q].close < extClose - margin))
              {
               if(q != m) break;                       // confirmed on an earlier bar: that signal belonged to that bar
               // confirmation on the bar that just closed: build the two targets
               double entryRef = g_r[m].close;
               int jm = H4IndexFor(ServerToUtc(g_r[m].time));
               if(jm < 3) break;
               double sc[], bc[], none[], smallTaken[];
               int nsc = 0, nbc = 0;
               SmallLevels(m, d, sc, nsc);
               BigLevels(jm, d, bc, nbc);
               ArrayResize(none, 1);
               double tp1 = 0.0, tp2 = 0.0;
               if(!TwoLevels(sc, nsc, entryRef, a, d, none, 0, tp1)) break;
               // the big-timeframe picker must also keep clear of BOTH small-timeframe targets, so recompute the pair
               double s1 = PickNear(sc, nsc, entryRef, a, d, none, 0);
               ArrayResize(smallTaken, 2);
               smallTaken[0] = s1; smallTaken[1] = tp1;
               if(!TwoLevels(bc, nbc, entryRef, a, d, smallTaken, 2, tp2)) break;
               g_sigDir = d; g_sigRetest = retest; g_sigTp1 = tp1; g_sigTp2 = tp2;
               return true;
              }
           }
         extClose = (d == -1) ? MathMin(extClose, g_r[q].close) : MathMax(extClose, g_r[q].close);
        }
     }
   return false;
  }

//+------------------------------------------------------------------+
//| orders                                                           |
//+------------------------------------------------------------------+
bool LotsForRisk(const int dir, const double price, const double sl, double &lots, double &riskMoney)
  {
   double profit = 0.0;
   ENUM_ORDER_TYPE ot = (dir > 0) ? ORDER_TYPE_BUY : ORDER_TYPE_SELL;
   if(!OrderCalcProfit(ot, _Symbol, 1.0, price, sl, profit)) return false;
   double lossPerLot = -profit;
   if(lossPerLot <= 0.0) return false;
   double want = (InpFixedLots > 0.0) ? InpFixedLots : AccountInfoDouble(ACCOUNT_BALANCE) * InpRiskPercent / 100.0 / lossPerLot;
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

bool SelectMyPosition(ulong &ticket)
  {
   for(int i = PositionsTotal() - 1; i >= 0; i--)
     {
      ulong t = PositionGetTicket(i);
      if(t == 0) continue;
      if(PositionGetString(POSITION_SYMBOL) != _Symbol) continue;
      if(PositionGetInteger(POSITION_MAGIC) != InpMagic) continue;
      ticket = t;
      return true;
     }
   return false;
  }

void PlaceTrade(const int m, const datetime barNow)
  {
   int d = g_sigDir;
   double a = g_atr[m];
   double ask = SymbolInfoDouble(_Symbol, SYMBOL_ASK), bid = SymbolInfoDouble(_Symbol, SYMBOL_BID);
   double fill = (d > 0) ? ask : bid;
   double tp1 = g_sigTp1, tp2 = g_sigTp2;
   if((tp1 - fill) * d <= 0.0 || (tp2 - tp1) * d <= 0.0) return;         // targets not beyond the entry / not in order
   double maxRisk = MathAbs(tp2 - fill) / 2.0;
   double stopStruct, structRisk;
   if(d > 0)
     {
      double lowest = g_r[g_sigRetest].low;
      for(int i = g_sigRetest; i <= m; i++) if(g_r[i].low < lowest) lowest = g_r[i].low;
      stopStruct = lowest - InpStopBufAtr * a;
      structRisk = fill - stopStruct;
     }
   else
     {
      double highest = g_r[g_sigRetest].high;
      for(int i = g_sigRetest; i <= m; i++) if(g_r[i].high > highest) highest = g_r[i].high;
      stopStruct = highest + InpStopBufAtr * a;
      structRisk = stopStruct - fill;
     }
   double risk = MathMin(maxRisk, MathMax(structRisk, InpMinRiskAtr * a));
   if(risk <= 0.0) return;
   double sl = NormalizeDouble(fill - d * risk, _Digits);
   double tp = NormalizeDouble(tp2, _Digits);
   double minDist = (double)SymbolInfoInteger(_Symbol, SYMBOL_TRADE_STOPS_LEVEL) * _Point;
   if(MathAbs(fill - sl) < minDist || MathAbs(tp - fill) < minDist) return;
   if(InpMaxSpreadPoints > 0 && SymbolInfoInteger(_Symbol, SYMBOL_SPREAD) > InpMaxSpreadPoints) return;
   double lots = 0.0, riskMoney = 0.0;
   if(!LotsForRisk(d, fill, sl, lots, riskMoney)) return;
   g_pendRisk = riskMoney; g_pendDir = d; g_pendTp1 = tp1; g_pendTp2 = tp2; g_pendBar = barNow;
   bool ok = (d > 0) ? g_trade.Buy(lots, _Symbol, 0.0, sl, tp, "CHAN EA") : g_trade.Sell(lots, _Symbol, 0.0, sl, tp, "CHAN EA");
   if(!ok) Print("Order failed: ", g_trade.ResultRetcode(), " ", g_trade.ResultRetcodeDescription());
   else PrintFormat("ENTRY,%s,%s,%s,tp1 %.5f,tp2 %.5f,sl %.5f", TimeToString(barNow, TIME_DATE | TIME_MINUTES), _Symbol, (d > 0 ? "LONG" : "SHORT"), tp1, tp2, sl);
  }

void ManageTp1()
  {
   if(!g_have || g_tp1Done) return;
   ulong ticket;
   if(!SelectMyPosition(ticket)) return;
   double bid = SymbolInfoDouble(_Symbol, SYMBOL_BID), ask = SymbolInfoDouble(_Symbol, SYMBOL_ASK);
   bool hit = (g_dir > 0 && bid >= g_tp1) || (g_dir < 0 && ask <= g_tp1);
   if(!hit) return;
   g_tp1Done = true;
   double vol = PositionGetDouble(POSITION_VOLUME);
   double step = SymbolInfoDouble(_Symbol, SYMBOL_VOLUME_STEP);
   double vmin = SymbolInfoDouble(_Symbol, SYMBOL_VOLUME_MIN);
   if(step <= 0.0) step = 0.01;
   double half = MathFloor((vol / 2.0) / step + 1e-9) * step;
   if(half >= vmin && vol - half >= vmin)
      g_trade.PositionClosePartial(ticket, half);
   if(PositionSelectByTicket(ticket))
     {
      double openPx = PositionGetDouble(POSITION_PRICE_OPEN);
      g_trade.PositionModify(ticket, NormalizeDouble(openPx, _Digits), PositionGetDouble(POSITION_TP));   // stop to the entry
     }
  }

void ManageTimeExits(const datetime barNow)
  {
   ulong ticket;
   if(!SelectMyPosition(ticket)) return;
   bool close = false;
   if(g_have && (long)(barNow - g_entryBar) >= (long)InpMaxHoldBars * TFSEC) close = true;
   MqlDateTime cd;
   TimeToStruct(barNow, cd);
   if(cd.day_of_week == 5 && (cd.hour > InpFridayCloseHour || (cd.hour == InpFridayCloseHour && cd.min >= InpFridayCloseMin))) close = true;
   if(close) g_trade.PositionClose(ticket);
  }

//+------------------------------------------------------------------+
void OnTick()
  {
   ManageTp1();
   datetime cur = iTime(_Symbol, PERIOD_M15, 0);
   if(cur == g_lastBar) return;
   g_lastBar = cur;

   if(!LoadRates()) return;
   int m = g_n - 2;                       // the bar that just closed; bar g_n-1 is the new one
   ManageTimeExits(g_r[g_n - 1].time);

   ulong ticket;
   if(SelectMyPosition(ticket)) return;   // one position per pair
   if(g_r[g_n - 1].time - g_r[m].time > 3 * TFSEC) return;
   double utcCur = ServerToUtc(g_r[g_n - 1].time);
   double binNow = MathFloor(utcCur / H4SEC) * H4SEC;
   if(binNow != g_h4Built)
     {
      BuildH4();
      BuildChannels();
      g_h4Built = binNow;
     }
   if(g_h4N < InpChannelBars + 15) return;
   if(FindSignal(m))
      PlaceTrade(m, g_r[g_n - 1].time);
  }

//+------------------------------------------------------------------+
//| R accounting: every closed trade (both halves) in R              |
//+------------------------------------------------------------------+
void LogTrade(const datetime openT, const datetime closeT, const int dir, const double r, const double profit)
  {
   PrintFormat("TRADE,%s,%s,%s,%s,%.3f,%.2f", TimeToString(openT, TIME_DATE | TIME_MINUTES), TimeToString(closeT, TIME_DATE | TIME_MINUTES), _Symbol, (dir > 0 ? "LONG" : "SHORT"), r, profit);
   if(!InpWriteCsv) return;
   int h = FileOpen("chan_ea_trades_" + _Symbol + "_" + IntegerToString(InpMagic) + ".csv", FILE_WRITE | FILE_READ | FILE_CSV | FILE_ANSI | FILE_COMMON | FILE_SHARE_READ, ',');
   if(h == INVALID_HANDLE) return;
   FileSeek(h, 0, SEEK_END);
   FileWrite(h, TimeToString(openT, TIME_DATE | TIME_MINUTES), TimeToString(closeT, TIME_DATE | TIME_MINUTES), _Symbol, (dir > 0 ? "LONG" : "SHORT"), DoubleToString(r, 3), DoubleToString(profit, 2));
   FileClose(h);
  }

void OnTradeTransaction(const MqlTradeTransaction &trans, const MqlTradeRequest &request, const MqlTradeResult &result)
  {
   if(trans.type != TRADE_TRANSACTION_DEAL_ADD) return;
   ulong deal = trans.deal;
   if(!HistoryDealSelect(deal)) return;
   if((long)HistoryDealGetInteger(deal, DEAL_MAGIC) != InpMagic) return;
   if(HistoryDealGetString(deal, DEAL_SYMBOL) != _Symbol) return;
   long entry = HistoryDealGetInteger(deal, DEAL_ENTRY);
   double vol = HistoryDealGetDouble(deal, DEAL_VOLUME);
   double prof = HistoryDealGetDouble(deal, DEAL_PROFIT) + HistoryDealGetDouble(deal, DEAL_COMMISSION) + HistoryDealGetDouble(deal, DEAL_SWAP);

   if(entry == DEAL_ENTRY_IN)
     {
      g_have = true; g_dir = g_pendDir; g_tp1 = g_pendTp1; g_tp2 = g_pendTp2; g_tp1Done = false;
      g_entryBar = g_pendBar; g_openTime = (datetime)HistoryDealGetInteger(deal, DEAL_TIME);
      g_riskMoney = g_pendRisk; g_openedVol = vol; g_closedVol = 0.0; g_profit = prof;
      return;
     }
   if(!g_have) return;
   g_closedVol += vol;
   g_profit += prof;
   if(g_closedVol >= g_openedVol - 1e-9)
     {
      double r = (g_riskMoney > 0.0) ? g_profit / g_riskMoney : 0.0;
      g_trN++;
      g_sumR += r;
      LogTrade(g_openTime, (datetime)HistoryDealGetInteger(deal, DEAL_TIME), g_dir, r, g_profit);
      g_have = false;
     }
  }
//+------------------------------------------------------------------+
