
from playwright.sync_api import sync_playwright

with sync_playwright() as p:
    for label, kwargs in (
        ("bundled chromium", {}),
        ("installed Edge", {"channel": "msedge"})
    ):
        try:
            browser = p.chromium.launch(headless=True, **kwargs)
            page = browser.new_page()
            page.set_content("<h1 id='t'>hello</h1>")
            print(f"OK with {label}:", page.inner_text("#t"))
            browser.close()
            break
        except Exception as e:
            print(f"FAILED with {label}: {str(e)[:200]}")
