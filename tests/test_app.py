import io
import os
import sys

import pytest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from app import create_app  # noqa: E402
from helpers import amount_in_words, inr  # noqa: E402


@pytest.fixture
def client(tmp_path):
    app = create_app({"TESTING": True, "DATABASE": str(tmp_path / "test.db"),
                      "UPLOAD_FOLDER": str(tmp_path / "uploads")})
    with app.test_client() as c:
        yield c


def register(c, email="test@mail.com", password="secret12"):
    return c.post("/register", data={"full_name": "Test User", "email": email,
                                      "password": password, "confirm": password}, follow_redirects=True)


def login(c, email="test@mail.com", password="secret12"):
    return c.post("/login", data={"email": email, "password": password}, follow_redirects=True)


def add_campaign(c, title="Test reel", brand="Test Brand", fee="10000"):
    return c.post("/campaigns/new", data={"title": title, "brand_name": brand, "fee": fee,
                                          "platform": "Instagram", "status": "Confirmed",
                                          "post_date": "2030-01-10"}, follow_redirects=True)


# ---- helpers ----

def test_amount_in_words():
    assert amount_in_words(125000) == "Rupees One Lakh Twenty Five Thousand Only"
    assert amount_in_words(21000.50) == "Rupees Twenty One Thousand and Fifty Paise Only"


def test_inr_format():
    assert inr(1250000) == "12,50,000.00"
    assert inr(999) == "999.00"


# ---- auth ----

def test_register_and_login(client):
    r = register(client)
    assert b"Account created" in r.data
    client.get("/logout")
    r = login(client)
    assert b"Dashboard" in r.data


def test_duplicate_email(client):
    register(client)
    client.get("/logout")
    r = register(client)
    assert b"already exists" in r.data


def test_password_mismatch(client):
    r = client.post("/register", data={"full_name": "A", "email": "a@b.com", "password": "secret12",
                                       "confirm": "different"}, follow_redirects=True)
    assert b"do not match" in r.data


def test_wrong_password(client):
    register(client)
    client.get("/logout")
    r = login(client, password="wrongpass")
    assert b"Wrong email or password" in r.data


def test_pages_need_login(client):
    for url in ["/dashboard", "/campaigns", "/invoices", "/moodboards", "/deadlines", "/scripts"]:
        r = client.get(url)
        assert r.status_code == 302
        assert "/login" in r.headers["Location"]


# ---- campaigns ----

def test_create_campaign_adds_posting_deadline(client):
    register(client)
    r = add_campaign(client)
    assert b"Campaign added" in r.data
    assert b"Post goes live" in r.data


def test_campaign_needs_title(client):
    register(client)
    r = client.post("/campaigns/new", data={"title": "", "brand_name": "X"}, follow_redirects=True)
    assert b"required" in r.data


def test_filter_campaigns(client):
    register(client)
    add_campaign(client, title="Reel one")
    client.post("/campaigns/new", data={"title": "Pitch two", "brand_name": "B", "status": "Pitched"})
    r = client.get("/campaigns?status=Pitched")
    assert b"Pitch two" in r.data and b"Reel one" not in r.data


def test_other_user_cannot_see_campaign(client):
    register(client)
    add_campaign(client)
    client.get("/logout")
    register(client, email="other@mail.com")
    assert client.get("/campaigns/1").status_code == 404


def test_delete_campaign(client):
    register(client)
    add_campaign(client)
    client.post("/campaigns/1/delete")
    assert client.get("/campaigns/1").status_code == 404


# ---- scripts ----

def test_script_versions(client):
    register(client)
    add_campaign(client)
    client.post("/scripts/new", data={"campaign_id": 1, "title": "Main script"})
    client.post("/scripts/1", data={"title": "Main script", "body": "first draft", "status": "Draft"})
    r = client.post("/scripts/1", data={"title": "Main script", "body": "second draft",
                                        "status": "Sent to Brand"}, follow_redirects=True)
    assert b"second draft" in r.data
    assert b"v2" in r.data  # older version listed


def test_script_autosave(client):
    register(client)
    add_campaign(client)
    client.post("/scripts/new", data={"campaign_id": 1, "title": "S"})
    r = client.post("/scripts/1/autosave", json={"body": "autosaved text"})
    assert r.json["ok"]
    assert b"autosaved text" in client.get("/scripts/1").data


# ---- deadlines ----

def test_deadline_toggle(client):
    register(client)
    add_campaign(client)
    client.post("/deadlines/add", data={"campaign_id": 1, "title": "Shoot", "kind": "Shoot",
                                        "due_date": "2000-01-01"})
    r = client.get("/deadlines")
    assert b"Overdue" in r.data
    client.post("/deadlines/2/toggle")
    r = client.get("/deadlines")
    assert b"Done (1)" in r.data


# ---- moodboards ----

def test_moodboard_image_upload(client):
    register(client)
    add_campaign(client)
    client.post("/moodboards/new", data={"campaign_id": 1, "name": "Mood"})
    png = (b"\x89PNG\r\n\x1a\n" + b"0" * 100)
    r = client.post("/moodboards/1/add", data={"item_type": "image", "caption": "ref",
                                               "image": (io.BytesIO(png), "ref.png")},
                    content_type="multipart/form-data", follow_redirects=True)
    assert b"ref.png" in r.data


def test_moodboard_rejects_bad_file(client):
    register(client)
    add_campaign(client)
    client.post("/moodboards/new", data={"campaign_id": 1, "name": "Mood"})
    r = client.post("/moodboards/1/add", data={"item_type": "image",
                                               "image": (io.BytesIO(b"hello"), "virus.exe")},
                    content_type="multipart/form-data", follow_redirects=True)
    assert b"Only PNG" in r.data


def test_moodboard_color_and_note(client):
    register(client)
    add_campaign(client)
    client.post("/moodboards/new", data={"campaign_id": 1, "name": "Mood"})
    client.post("/moodboards/1/add", data={"item_type": "color", "color": "#ff8800"})
    client.post("/moodboards/1/add", data={"item_type": "note", "note": "shoot at golden hour"})
    r = client.get("/moodboards/1")
    assert b"#ff8800" in r.data and b"golden hour" in r.data


# ---- invoices ----

def make_invoice(c, tax="18"):
    return c.post("/invoices/new", data={
        "invoice_no": "INV-TEST-001", "invoice_date": "2026-12-01", "due_date": "2026-12-15",
        "from_name": "Test User", "to_name": "Test Brand", "tax_rate": tax,
        "item_desc": ["Reel", "Stories"], "item_qty": ["1", "3"], "item_rate": ["10000", "1000"],
    }, follow_redirects=True)


def test_invoice_totals(client):
    register(client)
    r = make_invoice(client)
    assert b"Invoice created" in r.data
    assert b"13,000.00" in r.data   # subtotal
    assert b"2,340.00" in r.data    # 18% gst
    assert b"15,340.00" in r.data   # total


def test_invoice_needs_brand(client):
    register(client)
    r = client.post("/invoices/new", data={"from_name": "A", "to_name": "", "item_desc": ["x"],
                                           "item_qty": ["1"], "item_rate": ["5"]}, follow_redirects=True)
    assert b"Brand name is required" in r.data


def test_invoice_pdf_download(client):
    register(client)
    make_invoice(client)
    r = client.get("/invoices/1/pdf")
    assert r.status_code == 200
    assert r.mimetype == "application/pdf"
    assert r.data[:4] == b"%PDF"


def test_invoice_mark_paid(client):
    register(client)
    make_invoice(client)
    r = client.post("/invoices/1/status", follow_redirects=True)
    assert b"marked as Paid" in r.data


def test_invoice_prefill_from_campaign(client):
    register(client)
    add_campaign(client, brand="Nykaa", fee="25000")
    r = client.get("/invoices/new?campaign_id=1")
    assert b"Nykaa" in r.data and b"25000" in r.data


def test_profile_save(client):
    register(client)
    client.post("/profile", data={"full_name": "Test User", "pan": "abcde1234f", "upi_id": "test@upi"})
    r = client.get("/invoices/new")
    assert b"ABCDE1234F" in r.data and b"test@upi" in r.data
