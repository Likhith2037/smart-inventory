import os
import uuid

from playwright.sync_api import sync_playwright, expect


BASE = os.environ.get(
    "E2E_BASE_URL", "http://127.0.0.1:8001"
).rstrip("/")

BALANCE_ID = os.environ["E2E_BALANCE_ID"]


def stock_login(page, username, password):
    page.get_by_label("Username", exact=True).fill(username)
    page.get_by_label("Password or PIN").fill(password)
    page.get_by_role(
        "button", name="Sign in and view stock"
    ).click()


def portal_login(page, username, password):
    form = page.locator("#login")
    form.locator("input[name=username]").fill(username)
    form.locator("input[name=password]").fill(password)
    form.get_by_role("button", name="Sign in", exact=True).click()

    expect(page.locator("#workspace")).to_be_visible()
    expect(page.locator("#status")).to_have_text("Signed in.")


with sync_playwright() as playwright:
    browser = playwright.chromium.launch()
    page = browser.new_page(
        viewport={"width": 390, "height": 844}
    )

    # Sign in and issue one unit.
    page.goto(f"{BASE}/stock/{BALANCE_ID}/")

    stock_login(
        page,
        os.environ["E2E_USERNAME"],
        os.environ["E2E_PASSWORD"],
    )
    expect(page.locator("#stock")).to_be_visible()

    quantity_text = page.locator("#quantity").inner_text()
    before = int(quantity_text.split(" — ")[1].split()[0])
    assert before >= 1, "Receive some test stock before running this test."

    page.get_by_label("Quantity to issue").fill("1")
    page.get_by_role(
        "button", name="Issue stock", exact=True
    ).click()

    expect(page.locator("#quantity")).to_contain_text(
        f" — {before - 1} units available"
    )

    # Confirm the saved quantity survives a reload.
    page.reload()
    stock_login(
        page,
        os.environ["E2E_USERNAME"],
        os.environ["E2E_PASSWORD"],
    )
    expect(page.locator("#stock")).to_be_visible()
    expect(page.locator("#quantity")).to_contain_text(
        f" — {before - 1} units available"
    )
    expect(page.locator("#movements")).to_contain_text(
        "issue: 1 units"
    )

    # An unassigned storekeeper must be denied.
    stock_login(
        page,
        os.environ["E2E_DENIED_USERNAME"],
        os.environ["E2E_DENIED_PASSWORD"],
    )
    expect(page.locator("#status")).to_have_text(
        "You are not assigned to this location."
    )
    expect(page.locator("#stock")).to_be_hidden()

    # Verify logout revokes the browser's token.
    page.goto(BASE + "/")

    with page.expect_response("**/api/auth/login/") as login_response:
        portal_login(
            page,
            os.environ["E2E_USERNAME"],
            os.environ["E2E_PASSWORD"],
        )

    token = login_response.value.json()["access"]

    page.get_by_role(
        "button", name="Sign out", exact=True
    ).click()
    expect(page.locator("#workspace")).to_be_hidden()

    replay = page.request.get(
        BASE + "/api/stock/",
        headers={"Authorization": "Bearer " + token},
    )
    assert replay.status == 401, "Logout did not revoke the token."

    # Manager product creation, rename and deletion.
    if os.environ.get("E2E_MANAGER_USERNAME"):
        portal_login(
            page,
            os.environ["E2E_MANAGER_USERNAME"],
            os.environ["E2E_MANAGER_PASSWORD"],
        )
        expect(page.locator("#manager")).to_be_visible()

        sku = "E2E-" + uuid.uuid4().hex[:12]

        form = page.locator("#create-product")
        form.locator("input[name=sku]").fill(sku)
        form.locator("input[name=name]").fill("Browser test product")
        form.locator("input[name=location]").fill("NORTH")
        form.get_by_role(
            "button", name="Create product"
        ).click()

        expect(page.locator("#status")).to_have_text(
            "Product created with zero stock."
        )

        page.locator("#search input[name=search]").fill(sku)
        page.locator("#search button").click()
        expect(page.locator("#status")).to_have_text("Stock loaded.")

        row = page.locator("#stock-rows tr").filter(has_text=sku)
        expect(row).to_have_count(1)

        row.get_by_role(
            "button", name="Rename", exact=True
        ).click()

        edit_dialog = page.locator("#edit")
        expect(edit_dialog).to_be_visible()

        edit_dialog.locator("input[name=name]").fill(
            "Renamed in browser"
        )
        edit_dialog.get_by_role(
            "button", name="Save", exact=True
        ).click()

        expect(edit_dialog).to_be_hidden()
        expect(page.locator("#status")).to_have_text(
            "Product renamed."
        )
        expect(row).to_contain_text("Renamed in browser")

        page.once("dialog", lambda dialog: dialog.accept())
        row.get_by_role(
            "button", name="Delete unused"
        ).click()

        expect(page.locator("#status")).to_have_text(
            "Unused product deleted."
        )
        expect(row).to_have_count(0)
        expect(page.locator("#empty")).to_be_visible()

        print("PASS: manager create, rename and delete.")
    else:
        print("SKIPPED: manager checks; manager credentials missing.")

    browser.close()
    print("PASS: mobile stock, persistence, denied access and logout.")