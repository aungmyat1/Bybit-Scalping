//+------------------------------------------------------------------+
//| B1_Trend_EA.mq5                                                  |
//|                                                                  |
//| B1-C trend-following rule, transcribed from                     |
//| specs/b1-btcusdt-h4-v1.json "rules" and                          |
//| scripts/backtest_trend.py::backtest.                             |
//|                                                                  |
//| ENGINEERING_ONLY (D28, D29). This EA exists to prove that the     |
//| MQL5 implementation matches the Python one trade for trade, and  |
//| to expose the same rule as a decision funnel (one first-reject   |
//| rule id per scanned bar). It is not a trading system, it is not  |
//| approved, and its results never feed a gate, the trial ledger or |
//| B1's edge status.                                                |
//|                                                                  |
//| NATIVE MQL5 ONLY. Every bar read goes through CopyRates into a   |
//| MqlRates array; every order goes through CTrade with the result  |
//| checked. The MQL4-style predefined series (Close[], High[],      |
//| Time[], OrderSend) are not used: they are not MQL5, and a        |
//| reviewer cannot verify a rule written in a dialect that will not |
//| compile.                                                         |
//|                                                                  |
//| The rule, in the order the Python code applies it:               |
//|                                                                  |
//|   1. Act once per closed bar. Never on bar 0 (the forming bar).  |
//|   2. No signal before bar index 210 = max(55, 200) + 10.         |
//|   3. Long  if close > highest high of the prior 55 bars          |
//|            AND close > EMA(200).                                 |
//|      Short if close < lowest low of the prior 55 bars            |
//|            AND close < EMA(200).                                 |
//|      The signal bar is excluded from its own channel.            |
//|   4. Entry reference is the signal bar's close. In the Tester a  |
//|      market order fills on the first tick of the next bar, so    |
//|      the signal close is logged separately as the reference.     |
//|   5. Stop is the opposite side of the 55-bar channel, fixed.     |
//|   6. Exit, checked on each later bar:                            |
//|        stop touched  -> exit at the stop price;                  |
//|        else close beyond the prior 20-bar channel -> exit at     |
//|        that close.                                               |
//|      A bar that does both resolves to the stop.                  |
//|   7. One position at a time. The next signal is eligible from    |
//|      the bar after the exit bar.                                 |
//|   8. A trade still open at the end of the data is marked at the  |
//|      last closed bar's close, never dropped.                     |
//|                                                                  |
//| EMA HISTORY. The EMA is seeded with the first bar of the series  |
//| the EA can see, alpha = 2/(period+1), and never re-seeded. The   |
//| parity script re-seeds from the first bar of the EA's own        |
//| exported series, so both implementations start from the same     |
//| value. If the broker's history starts later than the project's   |
//| CSV, the two EMAs differ and parity will fail - correctly,       |
//| because a later start is a different indicator.                  |
//|                                                                  |
//| INPUTS (D29). The B1 *rule* stays locked; only the three cell    |
//| parameters are Tester inputs, and only so the frozen coarse      |
//| 3x3x3 grid (27 passes) can be walked without editing the source. |
//| The defaults 55/20/200 are the frozen cell, so a run with no     |
//| explicit cell is the frozen rule. InpLots is the owner's and is  |
//| never optimised (D1). No other input may be added: a fourth      |
//| input, or a finer step, is a new search, not this one (D29).     |
//+------------------------------------------------------------------+
#property copyright "Bybit AI Exec - ENGINEERING_ONLY (D28)"
#property version   "2.00"
#property strict

#include <Trade\Trade.mqh>

//--- The optimised cell (D29). Defaults are the frozen 55/20/200, so a run
//--- with no explicit cell is the frozen rule. The reasons 40..70, 10..30 and
//--- 150..250 (step 15/10/50) are recorded in docs/06-plans/B1_MT5_FUNNEL.md.
input int    InpEntry = 55;    // Breakout channel (D29 grid 40/55/70)
input int    InpExit  = 20;    // Trailing exit channel (D29 grid 10/20/30)
input int    InpEma   = 200;   // Trend filter EMA (D29 grid 150/200/250)

//--- The only owner-set input. The owner sets it; it is never optimised.
input double InpLots  = 0.01;  // Lot size (owner sets; never optimised)

//--- First scanned index is not a constant: it is max(InpEntry, InpEma) + 10,
//--- which is exactly `scripts/backtest_trend.backtest`'s
//--- `index = max(entry_lookback, ema_period) + 10`. For the default cell
//--- (55/200) it is 210, the value B1 is frozen with. Deriving it from the
//--- inputs is what makes a non-default cell comparable: a fixed 210 would let
//--- a 250-EMA cell scan before its EMA has any warm-up.
#define WARMUP_MARGIN 10

//--- Funnel rule ids, matching EDGELAB_PORT.md section 1. The EA logs the
//--- FIRST reject per scanned bar, exactly as the Python funnel does.
#define RULE_PASS           "PASS"
#define RULE_IN_POSITION    "FLAT_V1"
#define RULE_HISTORY        "HISTORY_READY_V1"
#define RULE_BREAKOUT       "DONCHIAN55_BREAKOUT_V1"
#define RULE_EMA            "EMA200_ALIGNED_V1"
#define RULE_STOP           "STOP_POSITIVE_V1"
#define RULE_FILL           "FILL_AT_SIGNAL_CLOSE_V1"

//--- Trade state. One position at a time, so one set of variables.
bool     g_inPosition      = false;
int      g_side            = 0;      // +1 long, -1 short
double   g_stop            = 0.0;
double   g_reference       = 0.0;    // signal bar close
datetime g_signalTime      = 0;
datetime g_lastExportedBar = 0;

//--- Export handles.
int      g_barHandle    = INVALID_HANDLE;
int      g_tradeHandle  = INVALID_HANDLE;
int      g_funnelHandle = INVALID_HANDLE;

CTrade   g_trade;

//+------------------------------------------------------------------+
//| Refuse to run outside the Strategy Tester.                       |
//|                                                                  |
//| D28 permits this EA only inside the Tester. A live chart run     |
//| would place orders on an account, which no card authorises.      |
//+------------------------------------------------------------------+
int OnInit()
{
   if(!MQLInfoInteger(MQL_TESTER))
   {
      Print("B1_Trend_EA: refusing to run outside the Strategy Tester. "
            "This EA is ENGINEERING_ONLY (D28).");
      return(INIT_FAILED);
   }

   if(InpLots <= 0.0)
   {
      Print("B1_Trend_EA: InpLots must be positive.");
      return(INIT_PARAMETERS_INCORRECT);
   }

   // D29: the three cell parameters must be positive integers. A zero or
   // negative channel is not a cell, it is a mistake, and it would make the
   // history guard pass on a one-bar window.
   if(InpEntry < 1 || InpExit < 1 || InpEma < 1)
   {
      Print("B1_Trend_EA: InpEntry, InpExit and InpEma must each be >= 1.");
      return(INIT_PARAMETERS_INCORRECT);
   }

   g_trade.SetExpertMagicNumber(0);
   g_trade.SetDeviationInPoints(0);
   g_trade.LogLevel(LOG_LEVEL_ERRORS);

   // FILE_COMMON so the parity script can read the exports without hunting for
   // the terminal's sandbox directory. FILE_ANSI with a comma separator gives
   // plain ASCII CSV, which is what the Python reader expects; the default
   // FILE_UNICODE would write UTF-16 and every field would arrive with a NUL
   // byte in it.
   g_barHandle = FileOpen("B1_bars_" + _Symbol + ".csv",
                          FILE_WRITE | FILE_CSV | FILE_COMMON | FILE_ANSI, ',');
   if(g_barHandle == INVALID_HANDLE)
   {
      Print("B1_Trend_EA: cannot open the bars export, err ", GetLastError());
      return(INIT_FAILED);
   }
   FileWrite(g_barHandle, "bar_open_utc", "open", "high", "low", "close",
             "volume", "turnover");

   g_tradeHandle = FileOpen("B1_trades_" + _Symbol + ".csv",
                            FILE_WRITE | FILE_CSV | FILE_COMMON | FILE_ANSI, ',');
   if(g_tradeHandle == INVALID_HANDLE)
   {
      Print("B1_Trend_EA: cannot open the trades export, err ", GetLastError());
      FileClose(g_barHandle);
      return(INIT_FAILED);
   }
   FileWrite(g_tradeHandle, "signal_time", "side", "reference_entry", "stop",
             "exit_time", "exit_price", "exit_reason");

   // F0 funnel export: one row per scanned candidate, its first-reject rule id
   // (or PASS), so the parity run can compare per-phase counts with the Python
   // funnel (docs/06-plans/B1_MT5_FUNNEL.md, EDGELAB_PORT.md section 1).
   g_funnelHandle = FileOpen("B1_funnel_" + _Symbol + ".csv",
                             FILE_WRITE | FILE_CSV | FILE_COMMON | FILE_ANSI, ',');
   if(g_funnelHandle == INVALID_HANDLE)
   {
      Print("B1_Trend_EA: cannot open the funnel export, err ", GetLastError());
      FileClose(g_barHandle);
      FileClose(g_tradeHandle);
      return(INIT_FAILED);
   }
   FileWrite(g_funnelHandle, "bar_time", "phase_reached", "reject_rule");

   return(INIT_SUCCEEDED);
}

//+------------------------------------------------------------------+
//| Close the exports. A trade still open is written as END.         |
//+------------------------------------------------------------------+
void OnDeinit(const int reason)
{
   MqlRates rates[];
   const int available = CopyRates(_Symbol, _Period, 0, 2, rates);

   // The last closed bar may never have been exported: OnTick exports when a
   // new bar opens, and the test can end mid-bar. Export it here so the parity
   // script sees the same series the EA traded.
   if(available >= 2 && rates[1].time != g_lastExportedBar)
      ExportBar(rates[1]);

   if(g_inPosition && available >= 2)
   {
      // Rule 8: a trade open at the end of the data is marked at the last
      // *closed* bar's close, which is what `backtest` does with
      // `bars[-1].close`. rates[0] is the forming bar and is not in the
      // exported series, so it must not be used here.
      WriteTrade(rates[1].time, rates[1].close, "END");
      g_inPosition = false;
   }

   if(g_barHandle != INVALID_HANDLE)
   {
      FileClose(g_barHandle);
      g_barHandle = INVALID_HANDLE;
   }
   if(g_tradeHandle != INVALID_HANDLE)
   {
      FileClose(g_tradeHandle);
      g_tradeHandle = INVALID_HANDLE;
   }
   if(g_funnelHandle != INVALID_HANDLE)
   {
      FileClose(g_funnelHandle);
      g_funnelHandle = INVALID_HANDLE;
   }
}

//+------------------------------------------------------------------+
//| The funnel export: one row per scanned candidate bar.            |
//|                                                                  |
//| `rule` is the FIRST reject, using the ids in EDGELAB_PORT.md     |
//| section 1, or PASS when the candidate became a trade. The phase  |
//| is derived from the rule, exactly as `funnel.py` sets it.        |
//+------------------------------------------------------------------+
void LogFunnel(const datetime barTime, const string rule)
{
   if(g_funnelHandle == INVALID_HANDLE)
      return;
   string phase = "CONTEXT";
   if(rule == RULE_HISTORY)    phase = "CONTEXT";
   if(rule == RULE_BREAKOUT)   phase = "LOCATION";
   if(rule == RULE_EMA)        phase = "TRIGGER";
   if(rule == RULE_STOP)       phase = "RISK";
   if(rule == RULE_PASS)       phase = "OUTCOME";
   FileWrite(g_funnelHandle,
             TimeToString(barTime, TIME_DATE | TIME_SECONDS),
             phase,
             rule);
}

//+------------------------------------------------------------------+
//| One row per closed bar, in the project's CSV format.             |
//+------------------------------------------------------------------+
void ExportBar(const MqlRates &bar)
{
   if(g_barHandle == INVALID_HANDLE)
      return;
   g_lastExportedBar = bar.time;
   // Server time, as the Tester reports it. The parity script applies the
   // server offset; it does not assume UTC.
   FileWrite(g_barHandle,
             TimeToString(bar.time, TIME_DATE | TIME_SECONDS),
             DoubleToString(bar.open,  _Digits),
             DoubleToString(bar.high,  _Digits),
             DoubleToString(bar.low,   _Digits),
             DoubleToString(bar.close, _Digits),
             DoubleToString((double)bar.tick_volume, 0),
             "0");
}

//+------------------------------------------------------------------+
//| One row per completed trade.                                     |
//+------------------------------------------------------------------+
void WriteTrade(const datetime exitTime, const double exitPrice,
                const string reason)
{
   if(g_tradeHandle == INVALID_HANDLE)
      return;
   FileWrite(g_tradeHandle,
             TimeToString(g_signalTime, TIME_DATE | TIME_SECONDS),
             (g_side > 0 ? "Buy" : "Sell"),
             DoubleToString(g_reference, _Digits),
             DoubleToString(g_stop, _Digits),
             TimeToString(exitTime, TIME_DATE | TIME_SECONDS),
             DoubleToString(exitPrice, _Digits),
             reason);
}

//+------------------------------------------------------------------+
//| EMA(InpEma) at `shift`, seeded with the first bar of the series. |
//|                                                                  |
//| `rates` is the whole series, oldest first, as CopyRates returns  |
//| it. The recurrence starts at rates[0].close and walks forward,   |
//| which is what the Python `ema()` does: it seeds from the first   |
//| value it is given and never re-seeds. A rolling window would be  |
//| a different indicator and would not match.                       |
//+------------------------------------------------------------------+
double EmaAt(const MqlRates &rates[], const int shift)
{
   const double alpha = 2.0 / ((double)InpEma + 1.0);
   double value = rates[0].close;
   for(int i = 1; i <= shift; i++)
      value = alpha * rates[i].close + (1.0 - alpha) * value;
   return(value);
}

//+------------------------------------------------------------------+
//| Highest high / lowest low of the `lookback` bars before `shift`. |
//|                                                                  |
//| The signal bar is excluded, which is what `donchian(bars, n)`    |
//| does in Python: it returns the range *before* the bar tested.    |
//| Returns false when there is not yet enough history, which is the |
//| Python `donchian` returning None.                                |
//+------------------------------------------------------------------+
bool Channel(const MqlRates &rates[], const int shift, const int lookback,
             double &upper, double &lower)
{
   if(shift + lookback >= ArraySize(rates))
      return(false);
   upper = rates[shift + 1].high;
   lower = rates[shift + 1].low;
   for(int i = shift + 2; i <= shift + lookback; i++)
   {
      if(rates[i].high > upper) upper = rates[i].high;
      if(rates[i].low  < lower) lower = rates[i].low;
   }
   return(true);
}

//+------------------------------------------------------------------+
//| Close the position and record the trade.                         |
//|                                                                  |
//| The result is checked. A close the broker rejected must not be   |
//| recorded as a completed trade: the trade list would then claim   |
//| an exit that never happened, and parity would compare against a  |
//| fiction.                                                         |
//+------------------------------------------------------------------+
bool CloseTrade(const datetime exitTime, const double price,
                const string reason)
{
   if(!g_trade.PositionClose(_Symbol))
   {
      Print("B1_Trend_EA: PositionClose failed, retcode ",
            g_trade.ResultRetcode(), " ", g_trade.ResultRetcodeDescription());
      return(false);
   }
   WriteTrade(exitTime, price, reason);
   g_inPosition = false;
   g_side       = 0;
   g_stop       = 0.0;
   g_reference  = 0.0;
   return(true);
}

//+------------------------------------------------------------------+
//| The rule, evaluated once per closed bar.                         |
//+------------------------------------------------------------------+
void OnTick()
{
   static datetime lastBar = 0;

   // D29/PDF: never read a series that is not synchronised. When the terminal
   // has just switched symbol or timeframe, Bars() can be stale; CopyRates on
   // an unsynchronised series returns a short count and the rule would then
   // scan the wrong bars. Skip the tick instead.
   if(!SeriesInfoInteger(_Symbol, _Period, SERIES_SYNCHRONIZED))
      return;

   const int total = Bars(_Symbol, _Period);
   if(total < 2)
      return;

   MqlRates rates[];
   // Oldest first, which is the order the Python code indexes. Ask for exactly
   // `total` bars: a short count means data is still arriving, so the last
   // closed bar cannot be trusted and the tick is skipped rather than acted on.
   const int count = CopyRates(_Symbol, _Period, 0, total, rates);
   if(count != total || count < 2)
   {
      Print("B1_Trend_EA: CopyRates returned ", count, " of ", total,
            " bars; skipping this tick.");
      return;
   }

   // Rule 1: act once per new bar, and only on a bar that has closed. When a
   // new bar opens, index count-2 is the bar that just closed.
   const datetime barTime = rates[count - 1].time;
   if(barTime == lastBar)
      return;
   lastBar = barTime;

   const int signalIndex = count - 2;
   ExportBar(rates[signalIndex]);

   // Rule 2: no signal before the warm-up index, counted from the oldest bar,
   // which is how the Python code counts. `+ 10` is the same margin
   // `backtest` uses; for the frozen cell this is 210. Bars before the warm-up
   // are not scanned at all, so they get no funnel row: `funnel.run_funnel`
   // starts its candidate list at `max(entry_lookback, ema_period) + 10` too.
   const int firstScanIndex = MathMax(InpEntry, InpEma) + WARMUP_MARGIN;
   if(signalIndex < firstScanIndex)
      return;

   // Rule 6: manage an open position before looking for a new one.
   if(g_inPosition)
   {
      const double high  = rates[signalIndex].high;
      const double low   = rates[signalIndex].low;
      const double close = rates[signalIndex].close;
      double upper, lower;

      if(g_side > 0)
      {
         // Rule 6: the stop wins when a bar does both.
         if(low <= g_stop)
         {
            CloseTrade(rates[signalIndex].time, g_stop, "STOP");
            // The exit bar is still a bar spent inside the trade, so the
            // Python funnel logs it as IN_POSITION. Log it here too, or the
            // per-bar comparison loses one row per trade.
            LogFunnel(rates[signalIndex].time, RULE_IN_POSITION);
            return;
         }
         if(Channel(rates, signalIndex, InpExit, upper, lower)
            && close < lower)
         {
            CloseTrade(rates[signalIndex].time, close, "TRAIL");
            LogFunnel(rates[signalIndex].time, RULE_IN_POSITION);
            return;
         }
      }
      else
      {
         if(high >= g_stop)
         {
            CloseTrade(rates[signalIndex].time, g_stop, "STOP");
            LogFunnel(rates[signalIndex].time, RULE_IN_POSITION);
            return;
         }
         if(Channel(rates, signalIndex, InpExit, upper, lower)
            && close > upper)
         {
            CloseTrade(rates[signalIndex].time, close, "TRAIL");
            LogFunnel(rates[signalIndex].time, RULE_IN_POSITION);
            return;
         }
      }
      // Rule 7: while in a position, no new signal is taken. The exit bar too
      // is a CONTEXT candidate rejected by FLAT_V1, which is what the Python
      // funnel logs (IN_POSITION) for every bar spent inside a trade.
      LogFunnel(rates[signalIndex].time, RULE_IN_POSITION);
      return;
   }

   // Rules 3 and 5: the signal and its stop.
   double upper, lower;
   if(!Channel(rates, signalIndex, InpEntry, upper, lower))
   {
      LogFunnel(rates[signalIndex].time, RULE_HISTORY);
      return;
   }

   const double entry = rates[signalIndex].close;
   int side = 0;
   double stop = 0.0;
   if(entry > upper)
   {
      side = +1;
      stop = lower;
   }
   else if(entry < lower)
   {
      side = -1;
      stop = upper;
   }
   else
   {
      LogFunnel(rates[signalIndex].time, RULE_BREAKOUT);
      return;
   }

   // Rule 3, the filter: an against-trend breakout is not a signal.
   const double emaValue = EmaAt(rates, signalIndex);
   if(side > 0 && !(entry > emaValue))
   {
      LogFunnel(rates[signalIndex].time, RULE_EMA);
      return;
   }
   if(side < 0 && !(entry < emaValue))
   {
      LogFunnel(rates[signalIndex].time, RULE_EMA);
      return;
   }

   if(MathAbs(entry - stop) <= 0.0)
   {
      LogFunnel(rates[signalIndex].time, RULE_STOP);
      return;
   }

   // Rule 4: the reference is the signal bar's close. The Tester fills the
   // market order on the first tick of the next bar, so the fill price and the
   // reference can differ; the reference is what parity compares.
   const bool opened = (side > 0)
      ? g_trade.Buy(InpLots, _Symbol, 0.0, 0.0, 0.0, "B1")
      : g_trade.Sell(InpLots, _Symbol, 0.0, 0.0, 0.0, "B1");
   if(!opened)
   {
      Print("B1_Trend_EA: entry failed, retcode ", g_trade.ResultRetcode(),
            " ", g_trade.ResultRetcodeDescription());
      // The signal passed every rule and the broker refused the order: a
      // rejected entry, not a rule reject. Log it as FILL so the funnel counts
      // the candidate as an execution attempt rather than as a rule failure.
      LogFunnel(rates[signalIndex].time, RULE_FILL);
      return;
   }

   // Every gating rule passed and the order was accepted: the candidate is a
   // trade, which is what the Python funnel records as PASS.
   LogFunnel(rates[signalIndex].time, RULE_PASS);

   g_inPosition = true;
   g_side       = side;
   g_stop       = stop;
   g_reference  = entry;
   g_signalTime = rates[signalIndex].time;
}
//+------------------------------------------------------------------+
