import os
import re
from pathlib import Path
from typing import Any

from dotenv import load_dotenv
from google import genai
from google.genai import types

from ai_engine.skincare_data import CONFLICT_RULES, INGREDIENTS_DB

ROOT_DIR = Path(__file__).resolve().parent.parent
load_dotenv(ROOT_DIR / ".env")

DEFAULT_MODELS = ["gemini-2.5-flash", "gemini-2.5-flash-lite", "gemini-2.0-flash"]

EMERGENCY_WORDS = {
    "swelling", "swollen", "hives", "trouble breathing", "chemical burn",
    "bleeding", "blisters", "pus", "severe burn", "severe pain", "allergic reaction",
}
PREGNANCY_WORDS = {"pregnant", "pregnancy", "breastfeeding", "expecting"}
GREETING_PATTERNS = re.compile(
    r"^\s*(hi+|hello+|hey+|hii+|yo+|sup|what'?s\s*up|whatsup|good\s*(morning|afternoon|evening)|namaste)(\s+\w+){0,3}[!.?]*\s*$",
    re.IGNORECASE,
)


class SkincareChatAssistant:
    """
    Context-aware Skincare Assistant:
    - Hard safety guardrails for medical emergencies & pregnancy
    - Google Gemini 2.5 Flash (when key configured) with conversation context
    - Smart intent-aware Offline Knowledge Engine (greetings, status check, layering conflicts, INCI lookup, off-topic redirect)
    """

    def __init__(self) -> None:
        self.api_key: str = os.getenv("GEMINI_API_KEY", "").strip()
        self.model_name: str = os.getenv("GEMINI_MODEL", "gemini-2.5-flash").strip()
        self.last_error: str | None = None

    def configure(self, api_key: str | None = None, model_name: str | None = None) -> dict[str, Any]:
        if api_key is not None:
            self.api_key = api_key.strip()
        if model_name:
            self.model_name = model_name.strip()
        self.last_error = None
        return self.get_status()

    def get_status(self) -> dict[str, Any]:
        return {
            "active_mode": "gemini" if self.api_key else "offline_assistant",
            "gemini_configured": bool(self.api_key),
            "gemini_model": self.model_name,
            "last_error": self.last_error,
        }

    def reply(
        self,
        message: str,
        user_context: dict[str, Any] | None = None,
        history: list[dict[str, str]] | None = None,
    ) -> dict[str, Any]:
        low = message.strip().lower()

        # 1. Hard medical red-flag guardrail (always runs first, online or offline)
        if any(w in low for w in EMERGENCY_WORDS):
            return {
                "reply": (
                    "⚠️ Safety Alert: Symptoms like swelling, hives, blistering, chemical burning, or severe pain "
                    "require medical attention—not an AI skincare routine.\n\n"
                    "1. Stop using the suspected product immediately and rinse gently with cool water.\n"
                    "2. Do not apply home remedies or active serums.\n"
                    "3. Consult a certified dermatologist or doctor promptly (seek urgent care if you have facial swelling or trouble breathing)."
                ),
                "provider": "safety_guardrail",
                "safety_flag": True,
            }

        # 2. Direct meta/status query so "is ai working?" gives an honest real-time status
        if any(p in low for p in ("is ai working", "ai working", "are you working", "which model", "offline mode", "api key")):
            st = self.get_status()
            if st["gemini_configured"]:
                extra = f" Last API note: {st['last_error']}" if st["last_error"] else " Gemini key is loaded and active."
                return {
                    "reply": f"AI Status: Live Gemini mode ({st['gemini_model']}).{extra} You can update or test your key anytime using the '⚙️ AI Mode' button in the top navbar.",
                    "provider": "system_status",
                }
            return {
                "reply": (
                    "AI Status: Currently running in Offline Skincare Knowledge Engine (no Gemini API key configured yet).\n"
                    "• Offline mode still answers ingredient lookups, layering conflict checks (e.g., Retinol + Salicylic Acid), and skin-type questions.\n"
                    "• To enable full conversational Gemini 2.5 Flash AI, click '⚙️ AI Mode' in the top-right navbar and paste your free Google AI Studio key."
                ),
                "provider": "system_status",
            }

        # 3. Try live Gemini when configured
        if self.api_key:
            ctx_parts = []
            if user_context:
                ctx_parts.append(
                    f"User Profile: Skin Type={user_context.get('skin_type')}, "
                    f"Concerns={user_context.get('concerns')}, Allergies={user_context.get('allergies')}, "
                    f"Budget={user_context.get('budget_tier')}."
                )
            if history:
                hist_lines = [f"{m.get('role', 'user').upper()}: {m.get('text', '')[:300]}" for m in history[-4:]]
                ctx_parts.append("Recent Chat:\n" + "\n".join(hist_lines))
            ctx_parts.append(f"Current User Message: {message}")
            prompt = "\n\n".join(ctx_parts)

            client = genai.Client(api_key=self.api_key)
            candidates = [self.model_name] + [m for m in DEFAULT_MODELS if m != self.model_name]
            for model in candidates:
                try:
                    resp = client.models.generate_content(
                        model=model,
                        contents=prompt,
                        config=types.GenerateContentConfig(
                            system_instruction=(
                                "You are SkinIQ, a friendly, concise, evidence-based skincare educator. "
                                "If the user just says hello, greet them warmly and ask about their skin goals. "
                                "If a question is off-topic (not skincare), politely steer back to skincare. "
                                "Never diagnose medical conditions; remind users to patch-test and see a dermatologist for severe issues."
                            ),
                            temperature=0.35,
                        ),
                    )
                    if resp.text and resp.text.strip():
                        self.model_name = model
                        self.last_error = None
                        return {"reply": resp.text.strip(), "provider": f"gemini ({model})"}
                except Exception as exc:
                    self.last_error = str(exc)[:220]
                    if "API_KEY_INVALID" in self.last_error or "401" in self.last_error:
                        break

        return {"reply": self._offline_reply(message, user_context), "provider": "offline_assistant"}

    @staticmethod
    def _offline_reply(message: str, user_context: dict[str, Any] | None = None) -> str:
        low = message.strip().lower()

        # Greeting intent
        if GREETING_PATTERNS.match(low):
            skin_note = f" I see your latest profile is set to **{user_context['skin_type']}** skin." if user_context else ""
            return (
                f"Hey! I'm SkinIQ (Offline Knowledge Mode).{skin_note}\n"
                "Try asking me:\n"
                "• \"Can I mix Retinol and Salicylic Acid?\"\n"
                "• \"What does Niacinamide do?\"\n"
                "• \"Best routine for oily acne-prone skin?\"\n"
                "(Want full conversational AI? Click '⚙️ AI Mode' in the top bar to add a free Gemini API key.)"
            )

        # Pregnancy safety intent
        if any(w in low for w in PREGNANCY_WORDS):
            return (
                "Pregnancy Skincare Note: Avoid Retinoids (Retinol, Adapalene, Tretinoin) and high-strength Salicylic Acid peels during pregnancy/breastfeeding. "
                "Gentler options like Azelaic Acid, Hyaluronic Acid, Ceramides, and Mineral Zinc Oxide SPF are commonly preferred—always confirm with your OB-GYN or dermatologist."
            )

        # Detect all ingredients mentioned in the message (supports layering questions!)
        found_keys = []
        for key, info in INGREDIENTS_DB.items():
            terms = [key, info["name"].lower()] + [a.lower() for a in info.get("aliases", [])]
            if any(re.search(rf"\b{re.escape(t)}\b", low) for t in terms):
                found_keys.append(key)

        if len(found_keys) >= 2:
            conflicts = []
            for a, b, msg in CONFLICT_RULES:
                if a in found_keys and b in found_keys:
                    conflicts.append(f"⚠️ {msg}")
            if conflicts:
                return "Layering Conflict Check:\n" + "\n".join(conflicts)
            names = ", ".join(INGREDIENTS_DB[k]["name"] for k in found_keys[:3])
            return f"✅ Good news: {names} have no known active conflict and can generally be layered safely (apply thinnest serum first, then moisturizer, and SPF in AM)."

        if len(found_keys) == 1:
            info = INGREDIENTS_DB[found_keys[0]]
            return (
                f"{info['name']} ({info['category']})\n"
                f"• Benefits: {', '.join(info['benefits'])}.\n"
                f"• Best for: {', '.join(info['suitable_for']) if info['suitable_for'] else 'Use caution on all skin types'}.\n"
                f"• Caution: {info['caution']}"
            )

        # Topic intents
        if any(w in low for w in ("sunscreen", "spf", "sun", "tan", "uv")):
            return "Apply broad-spectrum SPF 50 PA++++ (two-finger rule) every morning as your final AM step, and reapply every 2-3 hours outdoors. Oily skin works best with a matte gel; sensitive skin prefers Zinc Oxide."
        if any(w in low for w in ("acne", "pimple", "breakout", "oily", "pore", "blackhead")):
            return "For oily or acne-prone skin: Gentle Cleanser → 5% Niacinamide (or 2% Salicylic Acid 2-3x/week) → Oil-Free Gel Moisturizer → Non-Comedogenic SPF 50. Avoid heavy oils like Coconut Oil."
        if any(w in low for w in ("dry", "flaky", "barrier", "redness", "sensitive", "itch")):
            return "For dry or sensitive skin: switch to a fragrance-free, SLS-free cleanser, apply Hyaluronic Acid + Panthenol on damp skin, and seal with a Ceramide + Cica cream."
        if any(w in low for w in ("dark spot", "pigment", "dull", "glow", "tan", "mark")):
            return "For pigmentation & dullness: use Vitamin C or Alpha Arbutin in the morning paired with strict SPF 50, and Niacinamide or Azelaic Acid in the evening."
        if any(w in low for w in ("how to use", "help", "guide")):
            return "Quick Guide: 1) Complete your profile in 'Routine Planner' for an ML Skin Score & AM/PM plan. 2) Paste product labels in 'Ingredient Checker' to catch allergies/conflicts. 3) Log daily habits in 'Progress & Check-In'."

        # Honest off-topic / unrecognized redirect (NEVER repeats robotic routine!)
        return (
            "I'm specialized in skincare ingredients, routine layering, and skin-type guidance—I didn't recognize a skincare topic in that message.\n"
            "Try asking about a specific ingredient (Niacinamide, Retinol, Salicylic Acid, Vitamin C, Ceramides, Azelaic Acid), a layering pair, or a skin concern (acne, dryness, pigmentation, SPF)."
        )