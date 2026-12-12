"""Optional Edge smoke test. Uses an ephemeral local database."""
from pathlib import Path
import json
import os
from tempfile import TemporaryDirectory
from threading import Thread
from time import monotonic, sleep
from urllib.error import URLError
from urllib.request import urlopen

from playwright.sync_api import expect, sync_playwright
import uvicorn


def run():
    url = "http://127.0.0.1:8765"
    with TemporaryDirectory() as temp:
        os.environ["SENTINEL_DB"] = str(Path(temp) / "smoke.db")
        server = uvicorn.Server(uvicorn.Config("presentation.api.server:create_app", factory=True,
                                                host="127.0.0.1", port=8765))
        worker = Thread(target=server.run, daemon=True)
        worker.start()
        try:
            deadline = monotonic() + 10
            while monotonic() < deadline:
                try:
                    with urlopen(url, timeout=1) as response:
                        assert response.status == 200
                    break
                except URLError:
                    sleep(.2)
            else:
                raise RuntimeError("Local app did not respond")
            with sync_playwright() as playwright:
                browser = playwright.chromium.launch(channel="msedge")
                page = browser.new_page(viewport={"width": 1440, "height": 900})
                errors = []
                page.on("pageerror", lambda error: errors.append(str(error)))
                page.goto(url)
                expect(page.get_by_role("navigation").get_by_role("button")).to_have_count(4)
                page.get_by_role("navigation").get_by_role("button", name="Agents", exact=True).click()
                expect(page.locator('form[data-form="agent"]')).to_have_count(1)
                page.get_by_role("navigation").get_by_role("button", name="Mission", exact=True).click()
                page.get_by_role("button", name="Load demo").click()
                expect(page.get_by_role("heading", name="Legacy Payroll Evidence Assessment")).to_be_visible()
                page.get_by_label("Evidence JSON file").set_input_files({
                    "name": "service.json", "mimeType": "application/json",
                    "buffer": json.dumps({"source": "Browser smoke fixture", "asset": "192.168.56.20",
                                          "kind": "service", "observation": "Fictional file service inventory"}).encode(),
                })
                page.get_by_role("button", name="Import evidence record").click()
                expect(page.get_by_text("T-009 · Reporting", exact=False)).to_be_visible()
                page.get_by_role("button", name="Start", exact=True).click()
                page.get_by_role("button", name="Review approvals").click()
                page.get_by_role("button", name="Check 192.168.56.150").click()
                expect(page.get_by_text("policy-blocked", exact=True)).to_be_visible()
                reason = page.get_by_role("textbox", name="Decision reason")
                expect(reason).to_be_visible(timeout=15000)
                reason.fill("Synthetic evidence provenance reviewed")
                page.get_by_role("button", name="Approve offline review").click()
                expect(page.get_by_text("approved", exact=True)).to_be_visible()
                page.get_by_role("navigation").get_by_role("button", name="Mission", exact=True).click()
                expect(page.locator(".hero").get_by_text("completed", exact=True)).to_be_visible(timeout=15000)
                artifact_dir = os.environ.get("SENTINEL_SMOKE_ARTIFACTS")
                if artifact_dir:
                    page.screenshot(path=str(Path(artifact_dir) / "sentinel-dashboard.png"), full_page=True)
                page.get_by_role("navigation").get_by_role("button", name="Results", exact=True).click()
                page.get_by_text("Impact Assessment ·", exact=False).first.click()
                expect(page.locator("dd").get_by_text("Synthetic evidence provenance reviewed", exact=False)).to_be_visible()
                page.get_by_role("button", name="Draft completeness note").filter(visible=True).first.click()
                expect(page.get_by_text("deterministic / review-v1", exact=False)).to_be_visible()
                page.get_by_role("heading", name="Findings & Recommendations").scroll_into_view_if_needed()
                with page.expect_download() as download:
                    page.get_by_role("button", name="Download report JSON").click()
                assert download.value.suggested_filename == "sentinel-report.json"
                with page.expect_download() as pdf:
                    page.get_by_role("link", name="Download report PDF").click()
                assert pdf.value.path().read_bytes().startswith(b"%PDF")
                if artifact_dir:
                    pdf.value.save_as(Path(artifact_dir) / "sentinel-assessment.pdf")
                page.get_by_role("navigation").get_by_role("button", name="Settings", exact=True).click()
                page.get_by_role("button", name="Run benchmark").click()
                expect(page.get_by_text("5 / 5 cases passed", exact=False)).to_be_visible()
                page.set_viewport_size({"width": 390, "height": 844})
                page.get_by_role("navigation").get_by_role("button", name="Mission", exact=True).click()
                assert page.evaluate("document.documentElement.scrollWidth === innerWidth")
                assert not errors, errors
                browser.close()
        finally:
            server.should_exit = True
            worker.join(timeout=5)


if __name__ == "__main__":
    run()
    print("Browser smoke test passed.")
