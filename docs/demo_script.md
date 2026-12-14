# Unigent · three-minute demo

Open the [public demo](https://unigent-simulated.unhurriedthyme256.chatgpt.site) or the offline HTML at **Overview**. The cues in italics are actions. Allow a few seconds at each transition for viewers to read the screen.

### 0:00–0:25 · What happened?

*Point to SIMULATED, then Net P&L.*

“If a strategy loses ₹232, how would you check where the money went? Unigent lets me follow that result back to individual decisions. This is a read-only report from two simulated runs. Both start with one lakh rupees. Every price and instrument here is fictional.”

### 0:25–0:55 · Reproduce the experiment

*Show Run summary. Select Drawdown, then Equity.*

“The input is fixed at seed 42. We have 71 sessions from January to April. The rule compares a three-session average with a ten-session average and targets ten shares when the fast average is higher. The equity curve includes the value of shares still held. Drawdown measures how far the account has fallen from its previous peak. Here the largest decline is about 0.23 percent.”

### 0:55–1:30 · Follow a fill

*Show O621 and O592 in Orders. Select Fills and point to O592.*

“An order and a trade are different events. The last order, O621, is open because we ran out of sessions. The engine never invents another closing price. Look at O592 instead. The buyer allowed up to ₹107.69 per share. Ten shares actually filled at ₹98.40, which makes ₹984 of purchases. Add ₹1.19 of fees and the cash cost is ₹985.19. The order ID links these two views.”

### 1:30–1:55 · Explain a rejection

*Select Risk rejections. Show O351.*

“On February 28, the strategy wanted to sell ten LAB2 shares. The engine rejected that request because there weren’t enough settled shares available. A purchase can appear in ownership before those shares are free to sell. Keeping rejected orders visible helps explain why a signal didn’t become a trade.”

### 1:55–2:35 · Check the benchmark

*Open Compare runs. Pause on net P&L, trades and fees.*

“The moving average lost ₹232.12. Buy and hold lost ₹54.31 on the same dates. That leaves a gap of ₹177.81. Look at the trading activity. Nineteen fills incurred ₹170.52 in fees, while two fills incurred ₹7.11. Fees are already included in the results. Subtracting them again would double count them. The strategies also held different positions at different times, so fees alone cannot explain the entire gap.”

### 2:35–3:00 · State the limits

*Return to Overview and point to Read-only.*

“This example checks the mechanics. Seventy-one fictional sessions cannot establish profitability. Locally I can test other cost assumptions and study separate time periods. The public version is a single file, like a statement you can sort and inspect. It has no access to the account that produced it.”
