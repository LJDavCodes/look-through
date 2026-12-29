"""Shared by the tests: open the Dashboard's closed panels by clicking them, as a reader does."""
def unfold(pg, only='#view-dash'):
    pg.wait_for_selector(only + ' details.fold > summary')
    for d in pg.locator(only + ' details.fold').all():
        if d.is_visible() and d.get_attribute('open') is None: d.locator(':scope > summary').click()
    pg.wait_for_timeout(50)
