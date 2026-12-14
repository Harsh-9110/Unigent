# Phase 2 · Hand calculations for the daily engine

These are independent expected values, written before the tests and implementation. All amounts are **integer paise**, all quantities are whole shares. The charges, spreads, volume, cutoffs and settlement dates below are fictional test inputs. They are unsuitable for estimating Indian broker charges.

## A. Partial buy, expiry, sale and settlement

Opening cash is 10,000. The fixture charges 1 per share bought and 2 per share sold. Use a 10% price protection band, no spread or slippage, and a 50% daily volume cap. Each fill settles at the next observed session boundary. The strategy only submits the two targets below.

1. After D0 closes at 1,000, request eight shares. Hold 8 × (1,100 + 1) = 8,808. Cash remains 10,000. Spendable cash is 1,192. No D0 fill is possible.
2. D1 closes at 1,000 on volume 13. Floor(13 × 0.5) = 6. Buy six, pay 6,000 + 6, cancel the two remaining shares and release the unused hold. Until settlement the account owns six shares and can sell zero. The order history is NEW → ACK → PARTIAL → CANCELLED.
3. D2 settles the purchase. Close is 1,100. Target four shares, so reserve two shares and 4 in sale charges. Spendable cash is 3,990.
4. D3 closes at 1,200 with ample volume. Sell two for 2,400 receivable. Remove 2,000 of FIFO cost, recognise 400 gross profit and pay 4 in fees. The sale order is NEW → ACK → FILLED.
5. D4 settles the sale. The mark is unchanged. Only the cash classification changes.

| End | Settled cash | Sale due | Shares | Open basis | Gross realised | Unrealised | Cumulative fees | Equity |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| D0 | 10,000 | 0 | 0 | 0 | 0 | 0 | 0 | 10,000 |
| D1 | 3,994 | 0 | 6 | 6,000 | 0 | 0 | 6 | 9,994 |
| D2 | 3,994 | 0 | 6 | 6,000 | 0 | 600 | 6 | 10,594 |
| D3 | 3,990 | 2,400 | 4 | 4,000 | 400 | 800 | 10 | 11,190 |
| D4 | 6,390 | 0 | 4 | 4,000 | 400 | 800 | 10 | 11,190 |

Net change = 400 + 800 − 10 = 1,190. Independently, 6,390 + 4 × 1,200 − 10,000 = 1,190.

## B. FIFO across two lots

Start with 2,000 and zero charges. Buy three at 100 and two at 130, settling each purchase. Cash is 2,000 − 300 − 260 = 1,440. Sell four at 120. Proceeds are 480 and basis removed is 300 + 130 = 430. Realised profit is 50. One share with basis 130 remains. A 120 mark gives an unrealised loss of 10. Equity before settlement is 1,440 + 480 + 120 = 2,040. Settlement moves 480 to cash. A repeated delivery of the same fill changes nothing.

## C. Buying power and inventory

With 1,100 cash, a request for one share at a ceiling of 1,100 plus a 1 fee fails by one paisa. With 1,101 it succeeds, leaving zero spendable. A competing request must fail even if the first has not filled. A price of 1,101 exceeds the original ceiling and cancels the first order without spending cash. Selling one share from a flat account or selling a purchased share before settlement must fail. Rejections never reach matching.

## D. Adverse rounding and latency

At a raw close of 1,001, full spread 10 basis points and slippage 5 basis points, one side pays 10 basis points. The buy proxy is 1,002.001 rounded up to 1,003. The sell proxy is 999.999 rounded down to 999. Use a one-paisa tick. An extra session of delay moves a D0 decision from D1 to D2. A zero-volume eligible session cancels the whole remainder.

## E. Changes of unit and dividend income

Start with 5,000. Buy three at 1,000 without fees, then settle. A 2-for-1 split gives six shares at 500. A 1-for-1 bonus gives twelve at 250. The total basis stays 3,000. A dividend of 10 per share creates 120 receivable. With the raw mark now 240, equity is 2,000 + 120 + 12 × 240 = 5,000. The unrealised loss of 120 offsets the income. No payment date is supplied, so that 120 cannot finance another purchase.

## F. Residual paise

A lot of one share costing 101 becomes three after a 3-for-1 split. Selling one at 34 disposes of floor(101 / 3) = 33 basis, leaving 68. Selling the last two at 34 removes all 68. Total gross profit is 102 − 101 = 1. A fractional share entitlement must halt rather than lose the fraction.

## G. NSE delivery estimate, January 2025

Take a ₹1,00,000 delivery trade in the selected Zerodha retail example. The lines below are **paise** and use the dated assumptions in the [charge configuration](../configs/india.toml). The model rounds STT to the nearest rupee and other lines to paise, half up, on cumulative turnover per instrument, side and day. Real statement aggregation may differ.

| Component | Buy | Sell |
| --- | ---: | ---: |
| Brokerage | 0 | 0 |
| STT | 10,000 | 10,000 |
| NSE transaction | 297 | 297 |
| IPFT | 10 | 10 |
| SEBI turnover fee | 10 | 10 |
| Stamp duty | 1,500 | 0 |
| DP before GST | 0 | 1,300 |
| GST on taxable services | 57 | 291 |
| Total | 11,874 | 11,908 |

For the sale, taxable services sum to 1,617. Multiplying by 18% gives 291.06 paise, rounded to 291. If half the order fills twice, the second incremental charge is the full-day total less the first charge. It includes no second DP debit. At 0× the total is zero. At 2× the buy total is 23,748 paise. Never subtract execution friction again after booking the simulated price.

## H. Equity path

Starting equity 100 and daily endings 120, 90 and 108 give returns +20%, −25% and +20%. Net gain is 8, maximum peak-to-trough loss is 25% and total return is 8%. A constant path has zero volatility and undefined Sharpe.
