# Attributions

This project uses the following open-source libraries. All are MIT licensed,
which permits commercial use and modification provided the copyright notice is
retained.

- **edgartools** — https://github.com/dgunning/edgartools — MIT
  SEC EDGAR filings, XBRL financials, Forms 3/4/5 and 13F.
- **FinanceToolkit** — https://github.com/JerBouma/FinanceToolkit — MIT
  Financial ratios, valuation models, risk and performance metrics.
- **FinanceDatabase** — https://github.com/JerBouma/FinanceDatabase — MIT
  Symbol universe with sector and industry classification.

Financial data originates from **SEC EDGAR**, a public source.

Fund holdings, fees, returns, prices and company figures in `data/` are built
from public filings on SEC EDGAR: Form N-PORT, fund prospectuses and Form 10-K.

You can also add a holdings file from a fund's issuer (iShares/BlackRock,
Vanguard, State Street/SPDR). The page reads that file in your browser. This
project does not redistribute issuer files.

## Deliberately not used

**OpenBB** is excluded. It is AGPL licensed, whose network clause requires
publishing the entire source of any service built on it. It is also a direct
competitor in this space.
