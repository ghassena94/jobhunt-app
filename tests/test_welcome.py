"""The landing page and the logo: served by the app, and nothing on them is loaded from another site."""
import re

import pytest


def test_the_landing_page_is_served_and_everything_it_loads_is_there(client):
    page = client.get("/welcome/")
    assert page.status_code == 200 and "Land your first interview" in page.text
    loaded = re.findall(r'<(?:link|script|img)\b[^>]*?(?:href|src)="([^"]+)"', page.text)
    script = client.get("/welcome/welcome.js").text
    loaded += re.findall(r"from '([^']+)'", script)
    assert len(loaded) >= 6
    for address in loaded:
        assert "//" not in address
        assert client.get(str(page.url.join(address))).status_code == 200, address


@pytest.mark.parametrize("path", ["/", "/welcome/"])
def test_the_pages_carry_the_logo(client, path):
    assert re.search(r'<link rel="icon" href="[^"]*logo\.svg"', client.get(path).text)
    assert client.get("/logo.svg").headers["content-type"].startswith("image/svg+xml")
