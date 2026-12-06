# MetaTrader 5 cross-check of the RSI strategies

`RSI_Breakout_EA.mq5` re-implements RSI Breakout and RSI Open as an Expert Advisor so MetaTrader 5's own Strategy Tester can test them. It is an independent check on the Python engine (the audit's main recommendation). It was written without access to MetaTrader, so compile it first and report any error text.

## Steps

**A. Install and log in**
1. Install MetaTrader 5 (metatrader5.com, or your broker's download page) and start it.
2. File -> Open an Account. Pick a broker server whose symbol list has index CFDs (US500 / US100 / US30 type names), choose Demo, fill the form (deposit 5000, any leverage), and note the login number, password and server it shows once.
3. File -> Login to Trade Account: enter login, password, server. The bottom-right corner shows connection bars when it works.
4. View -> Market Watch (Ctrl+M) -> right-click -> Symbols -> Indices: show the S&P 500, Nasdaq 100 and Dow symbols and write down their exact names.
5. Tools -> Options -> Charts: set Max bars in chart to Unlimited.

**B. Create the Expert Advisor**
6. Press F4 (MetaEditor opens).
7. File -> New -> Expert Advisor (template) -> Next -> name `RSI_Breakout_EA` -> Next -> Next -> Finish.
8. Select everything in the new file, delete it, and paste the whole of `RSI_Breakout_EA.mq5`. Save (Ctrl+S).
9. Compile (F7). You want 0 errors (warnings are fine).

**C. Run it in the Strategy Tester**
10. Back in MetaTrader: View -> Strategy Tester (Ctrl+R).
11. Settings tab: Expert = RSI_Breakout_EA; Symbol = your S&P 500 name; Timeframe = M5; Dates = custom, 2021-01-01 to 2025-09-30; Execution = "Zero latency, ideal execution" first, "250 ms" later; Modelling = "Every tick based on real ticks"; Deposit = 5000; Optimization = off.
12. Inputs tab, per the table below. Then Start.
13. Read the result: Backtest tab (the "Quality of modelling" figure matters), Graph tab, Journal tab (every closed trade is printed as `TRADE,time,symbol,direction,R,profit`). A CSV also lands in the shared Common\Files folder (File -> Open Data Folder -> up one level -> Common\Files).
14. Repeat for the other two indices, then for RSI Open.

## Inputs

The tester's Inputs tab shows each input's label (it starts with the input's name), not just the bare name.

| Input | RSI Breakout | RSI Open |
|---|---|---|
| InpRsiHigh / InpRsiLow | 70 / 30 | 75 / 25 |
| InpAddToPosition | false | true |
| InpFirstSignalBarMin | 990 | 990 |
| InpLastSignalBarMin | 1370 | 1015 |
| InpExitFromMin | 1375 | 1375 |
| InpMagic | 52001 | 52002 |
| everything else | defaults | defaults |

The three session inputs are minutes after midnight in SERVER time. The defaults assume a server that runs on New York time plus 7 hours all year (09:30 New York = 16:30 server), which is common. To check yours, open a M5 chart of the index and find the bar where volume jumps at the US open: its time on the chart is the first signal bar. If it is not 16:30, shift all three numbers by the same difference.

## Differences from the Python engine (so a mismatch is not a surprise)
- MetaTrader bars are built from bid prices; the research uses the mid price for RSI and ATR.
- US holiday and early-close days are not handled here (the live module ends those sessions at 12:55 New York).
- Spread and fills come from the broker's own history, not from OANDA's.
- Size follows the balance as it changes; the research counts every trade as 1R.

## What to compare
Same dates and same index: the number of trades, the share of winners and the mean R per trade. Do not expect identical trades. Expect the same sign and a similar size of mean R, and treat a large gap as a reason to investigate one of the two engines.
