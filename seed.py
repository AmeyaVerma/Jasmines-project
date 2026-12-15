"""Fills the database with a demo account so the app can be shown without typing everything.

Run:  python seed.py
Login: demo@creatorhub.in / demo1234
"""
import os
import random
from datetime import date, timedelta

from werkzeug.security import generate_password_hash

from app import create_app
from db import execute, query

try:
    from PIL import Image, ImageDraw
except ImportError:
    Image = None

today = date.today()


def d(days):
    return (today + timedelta(days=days)).isoformat()


def make_image(path, colors, seed):
    """Simple soft gradient with a few circles, used as stand-in reference pictures."""
    random.seed(seed)
    w, h = 400, random.choice([300, 400, 500])
    img = Image.new("RGB", (w, h), colors[0])
    draw = ImageDraw.Draw(img)
    c1, c2 = colors[0], colors[1]
    for y in range(h):
        t = y / h
        col = tuple(int(c1[i] * (1 - t) + c2[i] * t) for i in range(3))
        draw.line([(0, y), (w, y)], fill=col)
    for _ in range(4):
        r = random.randint(30, 90)
        x, y = random.randint(0, w), random.randint(0, h)
        draw.ellipse([x - r, y - r, x + r, y + r], fill=colors[2])
    img.save(path)


def run():
    app = create_app()
    with app.app_context():
        if query("SELECT id FROM users WHERE email = ?", ("demo@creatorhub.in",), one=True):
            print("Demo data already there. Delete creatorhub.db to start fresh.")
            return

        uid = execute("""INSERT INTO users (full_name, email, password_hash, handle, phone, address, pan,
                         bank_name, account_name, account_no, ifsc, upi_id)
                         VALUES (?,?,?,?,?,?,?,?,?,?,?,?)""",
                      ("Riya Kapoor", "demo@creatorhub.in", generate_password_hash("demo1234"), "@riyaeatsmumbai",
                       "98200 12345", "12, Sea View Apartments, Bandra West, Mumbai 400050", "ABCPK1234D",
                       "HDFC Bank", "Riya Kapoor", "50100123456789", "HDFC0000123", "riyakapoor@okhdfc"))

        camps = [
            ("Monsoon chai reel", "Chaayos", "Neha Shah", "collabs@chaayos.example", "Instagram",
             "1 reel + 2 stories", 18000, "In Progress", d(-10), d(4), "They want the masala chai shown in the first 3 sec."),
            ("Street food trail vlog", "Swiggy", "Arjun Mehta", "creators@swiggy.example", "YouTube",
             "1 long video (8-10 min)", 45000, "Confirmed", d(-3), d(12), "Mention the promo code in description."),
            ("Diwali sweets unboxing", "Haldiram's", "Pooja Iyer", "marketing@haldirams.example", "Instagram",
             "2 reels", 30000, "Negotiating", None, d(25), "They offered 25k, I asked 30k."),
            ("Healthy breakfast series", "Yoga Bar", "Karan Rao", "influence@yogabar.example", "YouTube Shorts",
             "3 shorts", 21000, "Posted", d(-40), d(-6), ""),
            ("Cafe review collab", "Blue Tokai", "Sana Khan", "hello@bluetokai.example", "Instagram",
             "1 reel", 12000, "Paid", d(-60), d(-35), "Paid on time, good brand to work with again."),
            ("Kitchen gadget review", "Borosil", "", "", "Instagram", "1 reel + 1 post", 15000, "Pitched",
             None, None, "Sent media kit, waiting for reply."),
        ]
        cids = []
        for c in camps:
            cid = execute("""INSERT INTO campaigns (user_id, title, brand_name, brand_contact, brand_email, platform,
                             deliverables, fee, status, start_date, post_date, notes) VALUES (?,?,?,?,?,?,?,?,?,?,?,?)""",
                          (uid,) + c)
            cids.append(cid)

        # scripts
        s1 = execute("INSERT INTO scripts (campaign_id, title, body, status, brand_feedback, version) VALUES (?,?,?,?,?,?)",
                     (cids[0], "Chai reel - main script",
                      "HOOK:\nIt's raining in Mumbai and you know what that means...\n\n"
                      "MAIN PART:\n(close up of the cup) Chaayos masala chai, made the way you like it. "
                      "Less sugar, extra adrak, whatever you want. I ordered two with bun maska "
                      "and honestly the bun maska stole the show.\n\n"
                      "CTA:\nTag the person you'd share your chai with. Link in bio for 20% off on the app.",
                      "Changes Requested", "Please show the cup in the first 3 seconds and say 'customise your chai'.", 2))
        execute("INSERT INTO script_versions (script_id, version, body) VALUES (?,?,?)",
                (s1, 1, "HOOK:\nRainy day in Mumbai = chai time.\n\nMAIN PART:\nTrying Chaayos masala chai with bun maska.\n\nCTA:\nLink in bio."))
        execute("INSERT INTO scripts (campaign_id, title, body, status) VALUES (?,?,?,?)",
                (cids[0], "Story frames", "Frame 1: poll - cutting chai or full cup?\nFrame 2: swipe up to order", "Approved"))
        execute("INSERT INTO scripts (campaign_id, title, body, status) VALUES (?,?,?,?)",
                (cids[1], "Vlog outline", "Intro at Mohammed Ali Road\nStop 1: baida roti\nStop 2: malpua\n"
                 "Stop 3: order rest from Swiggy at home\nOutro + code", "Sent to Brand"))
        execute("INSERT INTO scripts (campaign_id, title, body, status) VALUES (?,?,?,?)",
                (cids[2], "Unboxing idea", "Open box slowly, ASMR sound of the wrapper...", "Draft"))
        execute("INSERT INTO scripts (campaign_id, title, body, status) VALUES (?,?,?,?)",
                (cids[3], "Short 1 - overnight oats", "Hook: 2 minute breakfast you make the night before.", "Approved"))

        # deadlines
        dl = [
            (cids[0], "Send final script", "Script", d(-1), 0),
            (cids[0], "Shoot at Bandra outlet", "Shoot", d(1), 0),
            (cids[0], "Send draft reel for approval", "Draft Video", d(2), 0),
            (cids[0], "Reel goes live", "Posting", d(4), 0),
            (cids[1], "Vlog outline to brand", "Script", d(-4), 1),
            (cids[1], "Shoot day", "Shoot", d(6), 0),
            (cids[1], "Video goes live", "Posting", d(12), 0),
            (cids[2], "Reply with final quote", "Other", d(0), 0),
            (cids[3], "Follow up on payment", "Payment", d(-2), 0),
            (cids[4], "Post reel", "Posting", d(-35), 1),
        ]
        for row in dl:
            execute("INSERT INTO deadlines (campaign_id, title, kind, due_date, done) VALUES (?,?,?,?,?)", row)

        # moodboards
        upload_dir = app.config["UPLOAD_FOLDER"]
        m1 = execute("INSERT INTO moodboards (campaign_id, name, description) VALUES (?,?,?)",
                     (cids[0], "Rainy chai mood", "Warm, cosy, window with rain, brown and orange tones"))
        m2 = execute("INSERT INTO moodboards (campaign_id, name, description) VALUES (?,?,?)",
                     (cids[1], "Street food colours", "Night market lights, busy frames"))
        palettes = [
            ((92, 64, 51), (214, 140, 69), (240, 200, 150)),
            ((40, 60, 80), (120, 150, 170), (200, 220, 230)),
            ((140, 80, 40), (230, 180, 110), (250, 235, 200)),
            ((30, 20, 50), (200, 60, 90), (255, 180, 60)),
            ((20, 30, 60), (240, 120, 40), (255, 220, 120)),
        ]
        if Image:
            for i, (board, caption) in enumerate([(m1, "window + rain light"), (m1, "cup close up colours"),
                                                  (m1, "bun maska plate"), (m2, "night stall lights"),
                                                  (m2, "orange glow")]):
                fname = f"demo_{i + 1}.png"
                make_image(os.path.join(upload_dir, fname), palettes[i], i)
                execute("INSERT INTO moodboard_items (moodboard_id, item_type, content, caption) VALUES (?,?,?,?)",
                        (board, "image", fname, caption))
        for row in [(m1, "color", "#8b5a3c", "chai brown"), (m1, "color", "#f2c38b", "warm light"),
                    (m1, "note", "Shoot near the window around 5 pm, rain sound in background, no music for first 2 sec", ""),
                    (m1, "link", "https://www.instagram.com/", "pacing reference"),
                    (m2, "color", "#d9482b", "chilli red"),
                    (m2, "note", "Handheld shots, fast cuts on every bite", "")]:
            execute("INSERT INTO moodboard_items (moodboard_id, item_type, content, caption) VALUES (?,?,?,?)", row)

        # invoices
        year = today.year
        user = query("SELECT * FROM users WHERE id = ?", (uid,), one=True)
        invs = [
            (cids[4], f"INV-{year}-001", d(-34), d(-20), "Blue Tokai Coffee Roasters",
             "Lower Parel, Mumbai 400013", "hello@bluetokai.example", "", 0,
             [("Instagram reel - Cafe review", 1, 12000)], "Paid"),
            (cids[3], f"INV-{year}-002", d(-5), d(10), "Sprout Life Foods Pvt. Ltd. (Yoga Bar)",
             "Bengaluru, Karnataka", "influence@yogabar.example", "29AAACS1234Q1Z5", 18,
             [("YouTube Shorts - breakfast series", 3, 7000)], "Unpaid"),
        ]
        for cid, no, idate, due, to_name, to_addr, to_email, to_gst, tax, items, status in invs:
            sub = sum(q * r for _, q, r in items)
            tax_amt = round(sub * tax / 100, 2)
            iid = execute("""INSERT INTO invoices (user_id, campaign_id, invoice_no, invoice_date, due_date,
                     from_name, from_address, from_email, from_phone, from_pan, bank_name, account_name,
                     account_no, ifsc, upi_id, to_name, to_address, to_email, to_gstin, tax_rate,
                     subtotal, tax_amount, total, notes, status)
                     VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
                          (uid, cid, no, idate, due, user["full_name"], user["address"], user["email"],
                           user["phone"], user["pan"], user["bank_name"], user["account_name"], user["account_no"],
                           user["ifsc"], user["upi_id"], to_name, to_addr, to_email, to_gst, tax,
                           sub, tax_amt, sub + tax_amt, "Payment within 15 days of the invoice date.", status))
            for desc, q, r in items:
                execute("INSERT INTO invoice_items (invoice_id, description, qty, rate, amount) VALUES (?,?,?,?,?)",
                        (iid, desc, q, r, q * r))
        print("Demo data added. Login with demo@creatorhub.in / demo1234")


if __name__ == "__main__":
    run()
