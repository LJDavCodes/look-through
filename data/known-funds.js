/* Common fund tickers (ETFs and index mutual funds). Hand-maintained and INCOMPLETE.
   A ticker on this list is treated as a fund awaiting its holdings file.
   A ticker not on this list is treated as a directly held company, and the page says so.
   Add a holdings file for any fund, listed or not; a file always wins.

   ALSO A FUND, WITHOUT BEING LISTED: any five-letter ticker ending in X. That is the
   US mutual fund naming convention (for example VTSAX), and it covers funds this list
   cannot keep up with. The rule is applied in index.html (MUTUAL_FUND_TICKER). It is
   not a bug if a five-letter X ticker is treated as a fund that is not on this list. */
window.LT_KNOWN_FUNDS = [
  "VOO","VTI","SPY","QQQ","IVV","VXUS","BND","SCHD","VT","VEA","VWO","IWM",
  "IWF","IYW","IWR","IWD","IWN","IJH","IJR","IEFA","IEMG","EFA","EEM","AGG",
  "TLT","IEF","SHY","LQD","HYG","BNDX","IUSB","VTEB","VCIT","BIL","GLD","SOXX",
  "SMH","XLK","XLF","XLE","XLV","XLY","XLP","XLI","XLU","XLB","XLRE","XLC","VNQ",
  "VGT","FTEC","VTV","VUG","VO","VB","VBR","VIG","VOOG","VOOV","ITOT","SCHX","SCHB",
  "SCHG","SCHV","SCHA","SCHE","SCHF","SPYG","SPYV","SPLG","MDY","SPLV","QQQM",
  "ARKK","ICLN","IBB","XBI","KWEB","FXAIX","FZROX","FXNAX","VTSAX","VFIAX","VTIAX"
];
