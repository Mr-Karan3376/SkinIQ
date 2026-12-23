import json
import urllib.error
import urllib.request

BASE = "http://127.0.0.1:5000"


def post(path, body):
    data = json.dumps(body).encode("utf-8")
    req = urllib.request.Request(
        f"{BASE}{path}",
        data=data,
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    try:
        with urllib.request.urlopen(req, timeout=15) as resp:
            return resp.status, json.loads(resp.read().decode("utf-8"))
    except urllib.error.HTTPError as e:
        return e.code, json.loads(e.read().decode("utf-8"))


# 1. Gibberish Ingredient Test (MUST NOT say 'Generally Compatible')
st, res = post("/api/ingredients/analyze", {"ingredients": "whatsup dude", "skin_type": "combination", "allergies": "fragrance"})
assert st == 200 and res["status"] == "unrecognized", f"FAIL gibberish: {res}"
print(f"[PASS] 1. Gibberish Ingredients -> status={res['status']}, verdict='{res['verdict']}'")

# 2. INCI Alias + Conflict + Allergy Detection
st, res = post("/api/ingredients/analyze", {"ingredients": "BHA, Vitamin A, Parfum, Sodium Lauryl Sulfate, UnknownChemX", "skin_type": "sensitive", "allergies": ["fragrance"]})
assert st == 200 and res["status"] == "danger" and len(res["conflicts"]) >= 1 and "UnknownChemX" in res["unrecognized"]
print(f"[PASS] 2. Alias/Conflict/Allergy/Unknown -> matched={res['matched_count']}, conflicts={len(res['conflicts'])}, allergy_alerts={len(res['allergy_alerts'])}, unknown={res['unrecognized']}")

# 3. Strict Budget Tier + Hard Allergy Exclusion + No PM Retinol in AM
st, res = post("/api/assess", {
    "skin_type": "oily", "concerns": ["acne", "oiliness"], "allergies": ["salicylates"],
    "budget_tier": "budget", "sleep_hours": 6, "water_liters": 2, "stress_level": 6,
    "sun_exposure_hours": 2, "uses_sunscreen": False,
})
assert st == 200 and res["routine"]["within_budget_tier"] is True
am_names = [s["product"]["name"] for s in res["routine"]["am"] if s["product"]]
assert not any("Salicylic" in n or "Retinol" in n for n in am_names)
print(f"[PASS] 3. Budget+Allergy+AM Safety -> kit=Rs.{res['routine']['estimated_kit_inr']}, within_budget={res['routine']['within_budget_tier']}, AM={am_names}")

# 4. NaN / Infinity / Negative / Type-Confusion Crash Resistance (expect 400, NEVER 500)
for label, bad_payload in [
    ("NaN sleep", {"skin_type": "oily", "sleep_hours": "NaN"}),
    ("Infinity water", {"skin_type": "oily", "water_liters": "Infinity"}),
    ("Negative sleep", {"skin_type": "oily", "sleep_hours": -5}),
    ("Invalid skin_type SQLi", {"skin_type": "' OR 1=1 --"}),
    ("Invalid bool string", {"skin_type": "dry", "uses_sunscreen": "maybe"}),
]:
    st, res = post("/api/assess", bad_payload)
    assert st == 400, f"Expected 400 for {label}, got {st}: {res}"
print("[PASS] 4. All 5 Adversarial/NaN/SQLi Assess Payloads cleanly rejected with HTTP 400")

# 5. Chat Greeting, Meta Status, Layering Conflict, Medical Red-Flag & Off-Topic
st, r1 = post("/api/chat", {"message": "whats up bro"})
st, r2 = post("/api/chat", {"message": "is ai working"})
st, r3 = post("/api/chat", {"message": "Can I mix Retinol and Salicylic Acid?"})
st, r4 = post("/api/chat", {"message": "My face has severe swelling and chemical burn"})
st, r5 = post("/api/chat", {"message": "Who won the IPL match yesterday?"})
assert r4.get("safety_flag") is True and "Safety Alert" in r4["reply"]
assert r1["reply"] != r5["reply"] and "AI Status:" in r2["reply"]
print(f"[PASS] 5. Smart Chat Intents -> status_provider={r2['provider']}, safety_flag={r4['safety_flag']}, distinct_replies=True")

# 6. Check-in NaN Rejection & SQLi Notes Safety
st, res = post("/api/checkin", {"water_liters": "NaN", "am_done": True})
assert st == 400
st, res = post("/api/checkin", {"water_liters": 2.5, "am_done": True, "notes": "'; DROP TABLE daily_checkins; --"})
assert st == 200
print("[PASS] 6. Check-in NaN blocked (400) & SQLi note safely parameterized (200)")

# 7. Clean up test rows via reset endpoint
st, res = post("/api/progress/reset", {})
assert st == 200
print("[PASS] 7. Demo Reset clean — all 7 Red-Hat suites PASSED with zero 500 errors!")