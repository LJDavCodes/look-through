/* Hand-written corrections to the SIC-derived sectors in sectors.js.
   Each block says why SIC was wrong. Check any line against the sector shown
   for that company on a published fund or index page. */
window.LT_SECTOR_OVERRIDES = {
  /* Communication Services. SIC files internet platforms and game publishers
     as computer programming and data services, and advertising agencies as
     business services. */
  "GOOGL":"Communication Services", "GOOG":"Communication Services", "META":"Communication Services",
  "RDDT":"Communication Services", "TTWO":"Communication Services", "EA":"Communication Services",
  "PINS":"Communication Services", "SNAP":"Communication Services", "MTCH":"Communication Services",
  "RBLX":"Communication Services", "TTD":"Communication Services", "OMC":"Communication Services",

  /* Information Technology. SIC files computers, networking and storage under
     industrial machinery, test and chip equipment under instruments or
     machinery, and IT consulting under management services. */
  "AAPL":"Information Technology", "CSCO":"Information Technology", "ANET":"Information Technology",
  "DELL":"Information Technology", "HPQ":"Information Technology", "HPE":"Information Technology",
  "IBM":"Information Technology", "SNDK":"Information Technology", "WDC":"Information Technology",
  "STX":"Information Technology", "NTAP":"Information Technology", "FFIV":"Information Technology",
  "ZBRA":"Information Technology", "GLW":"Information Technology", "KEYS":"Information Technology",
  "TDY":"Information Technology", "TRMB":"Information Technology",
  "LRCX":"Information Technology", "KLAC":"Information Technology", "TER":"Information Technology",
  "COHR":"Information Technology", "CDW":"Information Technology", "ACN":"Information Technology",
  "IT":"Information Technology", "FICO":"Information Technology", "ROP":"Information Technology",
  "PANW":"Information Technology", "FTNT":"Information Technology", "TEL":"Information Technology",
  "SMCI":"Information Technology", "P":"Information Technology", "AKAM":"Information Technology",

  /* Financials. SIC has no payment networks or financial data providers, so it
     files them as business services or credit reporting. */
  "V":"Financials", "MA":"Financials", "PYPL":"Financials", "FISV":"Financials", "FIS":"Financials",
  "GPN":"Financials", "CPAY":"Financials", "JKHY":"Financials", "XYZ":"Financials",
  "SPGI":"Financials", "MCO":"Financials", "MSCI":"Financials", "FDS":"Financials",

  /* Health Care. SIC files health insurers as insurance, drug distributors as
     wholesale, pharmacies as retail, contract research as management services,
     and some medical suppliers under rubber products. Drug developers file as research services. */
  "UNH":"Health Care", "ELV":"Health Care", "CI":"Health Care", "HUM":"Health Care",
  "CNC":"Health Care", "MOH":"Health Care", "MCK":"Health Care", "COR":"Health Care",
  "CAH":"Health Care", "INCY":"Health Care", "HSIC":"Health Care", "CVS":"Health Care", "IQV":"Health Care", "CRL":"Health Care",

  /* Consumer Staples. SIC files warehouse, discount and grocery retail as
     general retail, food distributors as wholesale, and household and personal
     products as chemicals or paper. */
  "WMT":"Consumer Staples", "COST":"Consumer Staples", "TGT":"Consumer Staples",
  "DG":"Consumer Staples", "DLTR":"Consumer Staples", "KR":"Consumer Staples",
  "SYY":"Consumer Staples", "CASY":"Consumer Staples", "PG":"Consumer Staples",
  "CL":"Consumer Staples", "KMB":"Consumer Staples", "CHD":"Consumer Staples",
  "CLX":"Consumer Staples", "EL":"Consumer Staples", "KVUE":"Consumer Staples",

  /* Consumer Discretionary. SIC files travel sites and cruise lines under
     transport, homebuilders under construction, footwear and leather goods
     under materials, and parts distributors as wholesale. */
  "BKNG":"Consumer Discretionary", "EXPE":"Consumer Discretionary", "CCL":"Consumer Discretionary",
  "RCL":"Consumer Discretionary", "NCLH":"Consumer Discretionary", "DHI":"Consumer Discretionary",
  "LEN":"Consumer Discretionary", "PHM":"Consumer Discretionary", "NVR":"Consumer Discretionary",
  "NKE":"Consumer Discretionary", "DECK":"Consumer Discretionary", "TPR":"Consumer Discretionary",
  "GPC":"Consumer Discretionary", "GRMN":"Consumer Discretionary", "DPZ":"Consumer Discretionary",

  /* Industrials. SIC files aircraft, missiles, rail and trucks with cars,
     defense electronics with medical instruments, electrical equipment with
     electronics, turbines and elevators with electronics, air conditioning with
     instruments, and payroll, waste, rental and business services elsewhere. */
  "GE":"Industrials", "RTX":"Industrials", "BA":"Industrials", "LMT":"Industrials",
  "NOC":"Industrials", "GD":"Industrials", "LHX":"Industrials", "HWM":"Industrials",
  "TDG":"Industrials", "HEI":"Industrials", "TXT":"Industrials", "HII":"Industrials",
  "HONA":"Industrials", "HON":"Industrials", "MMM":"Industrials", "EMR":"Industrials",
  "VRT":"Industrials", "HUBB":"Industrials", "AME":"Industrials", "ROK":"Industrials",
  "GNRC":"Industrials", "WAB":"Industrials", "PCAR":"Industrials",
  "UBER":"Industrials", "ADP":"Industrials", "BR":"Industrials",
  "EFX":"Industrials", "VRSK":"Industrials", "WM":"Industrials", "RSG":"Industrials",
  "ROL":"Industrials", "GEV":"Industrials", "BE":"Industrials", "OTIS":"Industrials",
  "AOS":"Industrials", "TT":"Industrials", "VLTO":"Industrials", "URI":"Industrials",
  "FAST":"Industrials", "ALLE":"Industrials", "CTAS":"Industrials", "CPRT":"Industrials", "LDOS":"Industrials",

  /* Energy. SIC files gas pipelines as utilities and oilfield equipment as
     machinery. */
  "WMB":"Energy", "KMI":"Energy", "TRGP":"Energy", "OKE":"Energy", "BKR":"Energy",

  /* No SIC code to use: new registrants after a reorganisation or rename, or
     companies missing from the SEC's current ticker list. */
  "XOM":"Energy", "WBD":"Communication Services", "EQR":"Real Estate",

  /* Materials and Real Estate. SIC files paint as retail, packaging with
     retail or metal products, and property data as software. */
 "SHW":"Materials", "AMCR":"Materials", "BALL":"Materials", "CSGP":"Real Estate"
};
