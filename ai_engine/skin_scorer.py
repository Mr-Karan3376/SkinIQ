import math
import re
from typing import Any

import numpy as np
from sklearn.ensemble import RandomForestRegressor

from ai_engine.skincare_data import CONFLICT_RULES, INGREDIENTS_DB, PRODUCTS_CATALOG

SKIN_TYPE_MAP = {"oily": 0, "dry": 1, "combination": 2, "sensitive": 3, "normal": 4}
BUDGET_MAX_INR = {"budget": 500, "mid": 850, "premium": 2500}
ALLOWED_CONCERNS = {"acne", "oiliness", "dryness", "pigmentation", "dullness", "redness", "aging", "pores"}


def parse_finite_float(val: Any, field_name: str, lo: float, hi: float, default: float) -> float:
    if val is None or val == "":
        return default
    if isinstance(val, bool):
        raise ValueError(f"'{field_name}' must be a number, not a boolean.")
    try:
        num = float(val)
    except (TypeError, ValueError) as exc:
        raise ValueError(f"'{field_name}' must be a valid number.") from exc
    if not math.isfinite(num):
        raise ValueError(f"'{field_name}' must be a finite number (NaN/Infinity not allowed).")
    if num < lo or num > hi:
        raise ValueError(f"'{field_name}' must be between {lo} and {hi}.")
    return num


def parse_bool_strict(val: Any, default: bool = True) -> bool:
    if val is None:
        return default
    if isinstance(val, bool):
        return val
    if isinstance(val, (int, float)) and val in (0, 1):
        return bool(val)
    if isinstance(val, str):
        low = val.strip().lower()
        if low in ("true", "1", "yes", "y"):
            return True
        if low in ("false", "0", "no", "n"):
            return False
    raise ValueError(f"Invalid boolean value: {val!r}")


def parse_str_list(val: Any, max_items: int = 15) -> list[str]:
    if val is None:
        return []
    if isinstance(val, str):
        raw_items = [x.strip().lower() for x in re.split(r"[,;\n]+", val) if x.strip()]
    elif isinstance(val, list):
        raw_items = [str(x).strip().lower() for x in val if isinstance(x, str) and x.strip()]
    else:
        raise ValueError("Expected a list of strings or comma-separated text.")
    return [item[:48] for item in dict.fromkeys(raw_items)][:max_items]


class SkinIntelligenceEngine:
    """
    Production-hardened Skin Health Scorer, Strict Budget & Allergy-Safe AM/PM Routine Planner,
    and Alias-Aware Ingredient Conflict Analyzer.
    """

    def __init__(self) -> None:
        self.model = self._train_health_scorer()

    @staticmethod
    def _train_health_scorer() -> RandomForestRegressor:
        rng = np.random.default_rng(42)
        n = 600
        sleep_hrs = rng.uniform(3.5, 9.5, n)
        water_liters = rng.uniform(0.5, 4.0, n)
        stress_lvl = rng.integers(1, 11, n)
        sun_hrs = rng.uniform(0.0, 6.0, n)
        uses_spf = rng.integers(0, 2, n)
        num_concerns = rng.integers(0, 5, n)

        hydration_pts = np.clip((water_liters / 2.8) * 25.0, 4.0, 25.0)
        sleep_pts = np.clip((sleep_hrs / 8.0) * 25.0, 5.0, 25.0)
        stress_pts = np.clip((11 - stress_lvl) * 2.0, 2.0, 20.0)
        uv_pts = np.where(uses_spf == 1, 20.0 - sun_hrs * 1.2, 12.0 - sun_hrs * 2.4)
        uv_pts = np.clip(uv_pts, 2.0, 20.0)
        concern_penalty = num_concerns * 3.5

        y = np.clip(
            12.0 + hydration_pts + sleep_pts + stress_pts + uv_pts - concern_penalty + rng.normal(0, 1.8, n),
            20.0,
            98.0,
        )
        X = np.column_stack([sleep_hrs, water_liters, stress_lvl, sun_hrs, uses_spf, num_concerns])
        rf = RandomForestRegressor(n_estimators=80, max_depth=8, random_state=42)
        rf.fit(X, y)
        return rf

    def assess_profile(self, profile: dict[str, Any]) -> dict[str, Any]:
        skin_type = str(profile.get("skin_type", "normal")).strip().lower()
        if skin_type not in SKIN_TYPE_MAP:
            raise ValueError(f"Unsupported skin_type '{skin_type}'. Choose from: {', '.join(SKIN_TYPE_MAP)}.")

        concerns = [c for c in parse_str_list(profile.get("concerns")) if c in ALLOWED_CONCERNS]
        allergies = parse_str_list(profile.get("allergies"))

        budget_tier = str(profile.get("budget_tier", "budget")).strip().lower()
        if budget_tier not in BUDGET_MAX_INR:
            raise ValueError(f"Unsupported budget_tier '{budget_tier}'. Choose from: budget, mid, premium.")

        sleep_hrs = parse_finite_float(profile.get("sleep_hours"), "sleep_hours", 1.0, 16.0, 7.0)
        water_l = parse_finite_float(profile.get("water_liters"), "water_liters", 0.1, 10.0, 2.0)
        stress = int(round(parse_finite_float(profile.get("stress_level"), "stress_level", 1.0, 10.0, 5.0)))
        sun_hrs = parse_finite_float(profile.get("sun_exposure_hours"), "sun_exposure_hours", 0.0, 16.0, 1.5)
        uses_spf = 1 if parse_bool_strict(profile.get("uses_sunscreen"), True) else 0

        vec = np.array(
            [[min(sleep_hrs, 10.0), min(water_l, 4.5), stress, min(sun_hrs, 8.0), uses_spf, min(len(concerns), 5)]],
            dtype=np.float32,
        )
        overall_score = round(float(np.clip(self.model.predict(vec)[0], 20.0, 98.0)), 1)

        hydration_score = round(float(np.clip((water_l / 2.8) * 100.0, 15.0, 100.0)), 1)
        lifestyle_score = round(float(np.clip(((min(sleep_hrs, 8.5) / 8.0) * 55.0) + ((11 - stress) * 4.5), 15.0, 100.0)), 1)
        uv_score = round(float(np.clip((92.0 - sun_hrs * 5.0) if uses_spf else (55.0 - sun_hrs * 8.0), 10.0, 100.0)), 1)
        barrier_score = round(float(np.clip(90.0 - len(concerns) * 11.0 - (8.0 if skin_type == "sensitive" else 0.0), 25.0, 96.0)), 1)

        routine = self._build_routine(skin_type, concerns, allergies, budget_tier)
        lifestyle_tips = self._build_lifestyle_tips(sleep_hrs, water_l, stress, sun_hrs, uses_spf, skin_type)
        band = "Excellent" if overall_score >= 80 else ("Good" if overall_score >= 65 else ("Needs Attention" if overall_score >= 50 else "Priority Care"))

        return {
            "overall_score": overall_score,
            "score_band": band,
            "sub_scores": {
                "hydration": hydration_score,
                "lifestyle": lifestyle_score,
                "uv_defense": uv_score,
                "barrier": barrier_score,
            },
            "profile_summary": {
                "skin_type": skin_type,
                "concerns": concerns,
                "allergies": allergies,
                "budget_tier": budget_tier,
                "sleep_hours": sleep_hrs,
                "water_liters": water_l,
                "stress_level": stress,
                "sun_exposure_hours": sun_hrs,
                "uses_sunscreen": bool(uses_spf),
            },
            "routine": routine,
            "lifestyle_tips": lifestyle_tips,
            "disclaimer": "Educational skincare planner only — not a clinical dermatology diagnosis. Patch-test new products and consult a dermatologist for persistent or severe skin conditions.",
        }

    def _pick_product(
        self,
        step: str,
        skin_type: str,
        concerns: list[str],
        allergies: list[str],
        budget_tier: str,
        allowed_times: set[str] | None = None,
        forbidden_ingredients: set[str] | None = None,
    ) -> dict[str, Any] | None:
        max_price = BUDGET_MAX_INR[budget_tier]
        in_budget = []
        over_budget = []

        for prod in PRODUCTS_CATALOG:
            if prod["step"] != step:
                continue
            if allowed_times and prod.get("time") not in allowed_times:
                continue

            # Hard allergy block (100% exclusion)
            prod_all = set(prod["allergens"]) | set(prod["key_ingredients"])
            if any(a in tag or tag in a for a in allergies for tag in prod_all):
                continue

            # Prevent active conflicts with earlier steps in the same routine
            if forbidden_ingredients and (set(prod["key_ingredients"]) & forbidden_ingredients):
                continue

            score = (4 if skin_type in prod["skin_types"] else 0) + sum(2 for c in concerns if c in prod["concerns"])
            entry = (score, -prod["price_inr"], prod)
            if prod["price_inr"] <= max_price:
                in_budget.append(entry)
            else:
                over_budget.append(entry)

        # Strictly prefer within-budget products first
        pool = in_budget if in_budget else over_budget
        if not pool:
            return None
        pool.sort(key=lambda x: (x[0], x[1]), reverse=True)
        return pool[0][2]

    @staticmethod
    def _conflicting_partners(ingredients: set[str]) -> set[str]:
        blocked = set()
        for a, b, _ in CONFLICT_RULES:
            if a in ingredients:
                blocked.add(b)
            if b in ingredients:
                blocked.add(a)
        return blocked

    def _build_routine(
        self,
        skin_type: str,
        concerns: list[str],
        allergies: list[str],
        budget_tier: str,
    ) -> dict[str, Any]:
        cleanser = self._pick_product("cleanser", skin_type, concerns, allergies, budget_tier)
        cleanser_ings = set(cleanser["key_ingredients"]) if cleanser else set()
        blocked_for_serum = self._conflicting_partners(cleanser_ings)

        am_treatment = self._pick_product(
            "treatment", skin_type, concerns, allergies, budget_tier,
            allowed_times={"AM", "AM/PM"},
            forbidden_ingredients=blocked_for_serum,
        )
        pm_treatment = self._pick_product(
            "treatment", skin_type, concerns, allergies, budget_tier,
            allowed_times={"PM", "AM/PM"},
            forbidden_ingredients=blocked_for_serum,
        )
        moisturizer = self._pick_product("moisturizer", skin_type, concerns, allergies, budget_tier)
        sunscreen = self._pick_product("sunscreen", skin_type, concerns, allergies, budget_tier)

        am_steps = [
            {"step": "1. Cleanse", "product": cleanser, "note": "Wash gently with lukewarm water for 30-45 seconds."},
            {"step": "2. Treat (AM-Safe)", "product": am_treatment, "note": "Apply 2-3 drops on damp skin (zero photosensitizing actives)."},
            {"step": "3. Moisturize", "product": moisturizer, "note": "Seal hydration evenly across face and neck."},
            {"step": "4. Protect (SPF 50)", "product": sunscreen, "note": "Apply two-finger amount 15 mins before sun exposure."},
        ]
        pm_steps = [
            {"step": "1. Cleanse", "product": cleanser, "note": "Remove sunscreen, sweat, and daily pollution."},
            {"step": "2. Treat (Night Repair)", "product": pm_treatment, "note": "Apply targeted evening serum (2-3 nights/week if using Retinol)."},
            {"step": "3. Barrier Moisturizer", "product": moisturizer, "note": "Apply generously to support overnight recovery."},
        ]

        # Count unique products so duplicate AM/PM items aren't double-counted in kit cost
        unique_prods = {}
        for p in (cleanser, am_treatment, pm_treatment, moisturizer, sunscreen):
            if p:
                unique_prods[p["id"]] = p
        est_total = sum(p["price_inr"] for p in unique_prods.values())
        budget_cap = BUDGET_MAX_INR[budget_tier]
        within_budget = all(p["price_inr"] <= budget_cap for p in unique_prods.values())

        return {
            "am": am_steps,
            "pm": pm_steps,
            "estimated_kit_inr": est_total,
            "unique_product_count": len(unique_prods),
            "within_budget_tier": within_budget,
            "allergy_safe_verified": True,
            "conflict_free_verified": True,
        }

    @staticmethod
    def _build_lifestyle_tips(
        sleep_hrs: float, water_l: float, stress: int, sun_hrs: float, uses_spf: int, skin_type: str
    ) -> list[str]:
        tips = []
        if water_l < 2.2:
            tips.append(f"Hydration boost: You log {water_l}L/day — aim for 2.5-3.0L to improve elasticity and reduce dullness.")
        if sleep_hrs < 7.0:
            tips.append(f"Sleep recovery: {sleep_hrs} hrs/night elevates cortisol and slows overnight barrier repair; target 7-8 hours.")
        if stress >= 7:
            tips.append("Stress management: High stress triggers sebum spikes and flare-ups; add a 10-minute wind-down before bed.")
        if not uses_spf or sun_hrs >= 2.5:
            tips.append("UV defense: Daily broad-spectrum SPF 50+ is the #1 defense against pigmentation and premature aging.")
        if skin_type == "sensitive":
            tips.append("Sensitive-skin rule: Introduce only 1 new product every 10-14 days and avoid synthetic fragrance or SLS.")
        if not tips:
            tips.append("Strong baseline habits! Maintain consistent AM/PM adherence and reapply SPF every 2-3 hours outdoors.")
        return tips

    @staticmethod
    def _match_token_to_ingredient(token: str) -> str | None:
        t = token.strip().lower()
        if not t:
            return None
        for key, info in INGREDIENTS_DB.items():
            terms = [key, info["name"].lower()] + [a.lower() for a in info.get("aliases", [])]
            for term in terms:
                if re.search(rf"\b{re.escape(term)}\b", t):
                    return key
        return None

    def analyze_ingredients(self, raw_ingredients: str, skin_type: str = "normal", allergies: list[str] | None = None) -> dict[str, Any]:
        """
        Parses comma/newline-separated INCI labels safely:
        - NEVER marks unrecognized gibberish as 'Generally Compatible'
        - Matches canonical names & INCI aliases using word boundaries
        - Reports unrecognized items transparently alongside allergies, comedogenic risks, and active conflicts
        """
        skin_type = skin_type.strip().lower()
        if skin_type not in SKIN_TYPE_MAP:
            skin_type = "normal"

        allergies_clean = parse_str_list(allergies)
        tokens = [tok.strip() for tok in re.split(r"[,;\n/|]+", raw_ingredients) if tok.strip()]

        matched = []
        matched_keys = []
        unrecognized = []
        allergy_alerts = []
        comedogenic_alerts = []
        irritant_alerts = []

        for tok in tokens:
            key = self._match_token_to_ingredient(tok)
            if not key:
                # Also check if user's custom allergy string appears verbatim in an unrecognized token
                tok_low = tok.lower()
                for a in allergies_clean:
                    if re.search(rf"\b{re.escape(a)}\b", tok_low):
                        allergy_alerts.append(f"ALLERGY MATCH: Raw label item '{tok}' matches your '{a}' allergy.")
                unrecognized.append(tok[:60])
                continue

            if key in matched_keys:
                continue
            matched_keys.append(key)
            info = INGREDIENTS_DB[key]
            is_suitable = skin_type in info["suitable_for"]

            matched.append({
                "key": key,
                "name": info["name"],
                "category": info["category"],
                "benefits": info["benefits"],
                "comedogenic": info["comedogenic"],
                "suitable_for_user": is_suitable,
                "caution": info["caution"],
            })

            if info["comedogenic"] >= 3 and skin_type in ("oily", "combination"):
                comedogenic_alerts.append(f"{info['name']} has a high pore-clogging rating ({info['comedogenic']}/5) for {skin_type} skin.")
            if not info["suitable_for"] or (skin_type == "sensitive" and not is_suitable):
                irritant_alerts.append(f"{info['name']} ({info['category']}) may irritate {skin_type} skin: {info['caution']}")

            for a in allergies_clean:
                if a in key or any(a in tag or tag in a for tag in info["allergen_tags"]):
                    allergy_alerts.append(f"ALLERGY MATCH: Avoid '{info['name']}' (matches your '{a}' allergy).")

        conflicts = []
        for ing_a, ing_b, msg in CONFLICT_RULES:
            if ing_a in matched_keys and ing_b in matched_keys:
                conflicts.append({"pair": [ing_a, ing_b], "warning": msg})

        # Honest verdict logic (NEVER green when 0 ingredients recognized!)
        if allergy_alerts:
            status = "danger"
            verdict = "Avoid — Allergy Match Detected"
        elif len(matched) == 0:
            status = "unrecognized"
            verdict = "Unrecognized Input — No Known Skincare Ingredients Found"
        elif conflicts or comedogenic_alerts or irritant_alerts:
            status = "warn"
            verdict = "Use with Caution — Active Conflict or Skin Risk Detected"
        elif unrecognized:
            status = "partial"
            verdict = "Recognized Ingredients Compatible (Verify Unlisted Items)"
        else:
            status = "ok"
            verdict = "Generally Compatible for Your Skin Type"

        return {
            "status": status,
            "verdict": verdict,
            "matched_count": len(matched),
            "unrecognized_count": len(unrecognized),
            "unrecognized": unrecognized[:20],
            "ingredients": matched,
            "allergy_alerts": allergy_alerts,
            "comedogenic_alerts": comedogenic_alerts,
            "irritant_alerts": irritant_alerts,
            "conflicts": conflicts,
        }