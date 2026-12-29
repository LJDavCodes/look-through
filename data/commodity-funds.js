/* Commodity and crypto products. Hand-maintained and INCOMPLETE. Nothing here comes from a filing,
   and the page says so wherever it uses this list.

   A listed ticker is treated as a fund that holds no company stock: its whole value goes
   to the non-equity total. An uploaded holdings file always wins over this list.

   filesNport false: a trust or pool that is not a registered investment company, so it
   files no N-PORT. filesNport true: a registered fund that does file N-PORT. If the
   pipeline has built its filing, the page uses the filing instead of this list.

   n is the name in the SEC's own ticker list. Four trusts that share one filer carry their
   own fund's name. The name changes no figure.

   crypto true: a trust that holds a coin, or the coin itself. BTC, ETH and XRP are tickers
   of trusts and also what people type for the coin. Both hold no company stock, so one row
   serves both. A coin whose symbol is a listed company, such as LTC, LINK or SOL, is left out, and so
   is any trust whose ticker is also a company in the filings, such as BAR. */
window.LT_COMMODITY_FUNDS = {
  GLD:{filesNport:false, n:"SPDR Gold Trust"},
  GLDM:{filesNport:false, n:"World Gold Trust"},
  IAU:{filesNport:false, n:"iShares Gold Trust"},
  IAUM:{filesNport:false, n:"iShares Gold Trust Micro"},
  SGOL:{filesNport:false, n:"abrdn Gold ETF Trust"},
  AAAU:{filesNport:false, n:"Goldman Sachs Physical Gold ETF"},
  OUNZ:{filesNport:false, n:"VanEck Merk Gold ETF"},
  SLV:{filesNport:false, n:"iShares Silver Trust"},
  SIVR:{filesNport:false, n:"abrdn Silver ETF Trust"},
  PPLT:{filesNport:false, n:"abrdn Platinum ETF Trust"},
  PALL:{filesNport:false, n:"abrdn Palladium ETF Trust"},
  DBC:{filesNport:false, n:"Invesco DB Commodity Index Tracking Fund"},
  GSG:{filesNport:false, n:"iShares S&P GSCI Commodity-Indexed Trust"},
  DBA:{filesNport:false, n:"Invesco DB Agriculture Fund"},
  DBO:{filesNport:false, n:"Invesco DB Oil Fund"},
  DBP:{filesNport:false, n:"Invesco DB Precious Metals Fund"},
  USO:{filesNport:false, n:"United States Oil Fund, LP"},
  BNO:{filesNport:false, n:"United States Brent Oil Fund, LP"},
  UGA:{filesNport:false, n:"United States Gasoline Fund, LP"},
  UNG:{filesNport:false, n:"United States Natural Gas Fund, LP"},
  CPER:{filesNport:false, n:"United States Copper Index Fund"},
  CORN:{filesNport:false, n:"Teucrium Corn Fund"},
  WEAT:{filesNport:false, n:"Teucrium Wheat Fund"},
  SOYB:{filesNport:false, n:"Teucrium Soybean Fund"},
  PDBC:{filesNport:true, n:"Invesco Optimum Yield Diversified Commodity Strategy No K-1 ETF"},
  IBIT:{filesNport:false, crypto:true, n:"iShares Bitcoin Trust ETF"},
  FBTC:{filesNport:false, crypto:true, n:"Fidelity Wise Origin Bitcoin Fund"},
  GBTC:{filesNport:false, crypto:true, n:"Grayscale Bitcoin Trust ETF"},
  BITB:{filesNport:false, crypto:true, n:"Bitwise Bitcoin ETF"},
  BTC:{filesNport:false, crypto:true, n:"Bitcoin, or Grayscale Bitcoin Mini Trust ETF"},
  HODL:{filesNport:false, crypto:true, n:"VanEck Bitcoin ETF"},
  BRRR:{filesNport:false, crypto:true, n:"CoinShares Bitcoin ETF"},
  EZBC:{filesNport:false, crypto:true, n:"Franklin Templeton Digital Holdings Trust"},
  BTCO:{filesNport:false, crypto:true, n:"Invesco Galaxy Bitcoin ETF"},
  BTCW:{filesNport:false, crypto:true, n:"WisdomTree Bitcoin Fund"},
  TBIT:{filesNport:false, crypto:true, n:"21Shares Bitcoin ETF"},
  MSBT:{filesNport:false, crypto:true, n:"Morgan Stanley Bitcoin Trust"},
  ETHA:{filesNport:false, crypto:true, n:"iShares Ethereum Trust ETF"},
  FETH:{filesNport:false, crypto:true, n:"Fidelity Ethereum Fund"},
  ETHE:{filesNport:false, crypto:true, n:"Grayscale Ethereum Staking ETF"},
  ETH:{filesNport:false, crypto:true, n:"Ethereum, or Grayscale Ethereum Staking Mini ETF"},
  ETHW:{filesNport:false, crypto:true, n:"Bitwise Ethereum ETF"},
  ETHV:{filesNport:false, crypto:true, n:"VanEck Ethereum ETF"},
  QETH:{filesNport:false, crypto:true, n:"Invesco Galaxy Ethereum ETF"},
  EZET:{filesNport:false, crypto:true, n:"Franklin Ethereum Trust"},
  TETH:{filesNport:false, crypto:true, n:"21Shares Ethereum Staking ETF"},
  ETHB:{filesNport:false, crypto:true, n:"iShares Staked Ethereum Trust ETF"},
  GSOL:{filesNport:false, crypto:true, n:"Grayscale Solana Staking ETF"},
  BSOL:{filesNport:false, crypto:true, n:"Bitwise Solana Staking ETF"},
  FSOL:{filesNport:false, crypto:true, n:"Fidelity Solana Fund"},
  VSOL:{filesNport:false, crypto:true, n:"VanEck Solana ETF"},
  TSOL:{filesNport:false, crypto:true, n:"21Shares Solana Staking ETF"},
  SOEZ:{filesNport:false, crypto:true, n:"Franklin Solana Trust"},
  XRP:{filesNport:false, crypto:true, n:"XRP, or Bitwise XRP ETF"},
  TOXR:{filesNport:false, crypto:true, n:"21Shares XRP ETF"},
  GXRP:{filesNport:false, crypto:true, n:"Grayscale XRP Trust ETF"},
  XRPZ:{filesNport:false, crypto:true, n:"Franklin XRP Trust"},
  XRPC:{filesNport:false, crypto:true, n:"Canary XRP ETF"},
  GDOG:{filesNport:false, crypto:true, n:"Grayscale Dogecoin Trust ETF"},
  TDOG:{filesNport:false, crypto:true, n:"21Shares Dogecoin ETF"},
  LTCC:{filesNport:false, crypto:true, n:"Canary Litecoin ETF"},
  BITW:{filesNport:false, crypto:true, n:"Bitwise 10 Crypto Index ETF"},
  GDLC:{filesNport:false, crypto:true, n:"Grayscale CoinDesk Crypto 5 ETF"},
  NCIQ:{filesNport:false, crypto:true, n:"Hashdex Nasdaq CME Crypto Index ETF"},
  EZPZ:{filesNport:false, crypto:true, n:"Franklin Crypto Trust"},
  DOGE:{filesNport:false, crypto:true, n:"Dogecoin"}
};

/* Money market funds. Hand-maintained and INCOMPLETE, from the SEC's own ticker list.
   They hold short-term debt, never company stock, and file a different form. */
window.LT_MONEY_MARKET = ['SPAXX','FDRXX','FZFXX','SPRXX','FDLXX','FZDXX','FZCXX',
  'VMFXX','VMRXX','VUSXX','SWVXX','SNVXX','SNSXX','SNOXX','SWGXX'];
