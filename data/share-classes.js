/* Share classes that are one company. FALLBACK ONLY, hand-maintained and INCOMPLETE.
   Where a holding carries an LEI, the LEI decides the company (same LEI, same issuer),
   and this list is not consulted. It applies only to holdings that arrive without an LEI,
   such as uploaded CSV files. data/companies.js, built from those LEIs, does the joining.
   A pair that is not listed here appears as two separate rows.
   Each group is [label order, members]; the row is labelled with the members joined by " + ". */
window.LT_SHARE_CLASS_PAIRS = [
  ["GOOGL", "GOOG"],
  ["BRK.A", "BRK.B"],
  ["FOXA", "FOX"],
  ["NWSA", "NWS"]
];
