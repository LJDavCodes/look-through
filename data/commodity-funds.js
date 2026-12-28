/* Commodity products. Hand-maintained and INCOMPLETE. Nothing here comes from a filing,
   and the page says so wherever it uses this list.

   A listed ticker is treated as a fund that holds no company stock: its whole value goes
   to the non-equity total. An uploaded holdings file always wins over this list.

   filesNport false: a trust or pool that is not a registered investment company, so it
   files no N-PORT. filesNport true: a registered fund that does file N-PORT. If the
   pipeline has built its filing, the page uses the filing instead of this list.

   Which commodity each one holds is left out on purpose. It changes no figure. */
window.LT_COMMODITY_FUNDS = {
  GLD:{filesNport:false}, GLDM:{filesNport:false}, IAU:{filesNport:false}, IAUM:{filesNport:false},
  SGOL:{filesNport:false}, SLV:{filesNport:false}, SIVR:{filesNport:false}, PPLT:{filesNport:false},
  PALL:{filesNport:false}, DBC:{filesNport:false}, GSG:{filesNport:false}, USO:{filesNport:false},
  UNG:{filesNport:false}, PDBC:{filesNport:true}
};

/* Money market funds. Hand-maintained and INCOMPLETE, from the SEC's own ticker list.
   They hold short-term debt, never company stock, and file a different form. */
window.LT_MONEY_MARKET = ['SPAXX','FDRXX','FZFXX','SPRXX','FDLXX','FZDXX','FZCXX',
  'VMFXX','VMRXX','VUSXX','SWVXX','SNVXX','SNSXX','SNOXX','SWGXX'];
