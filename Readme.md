# SkinIQ — AI Skin Intelligence & Personalized Skincare Planner

A full-stack Flask + Scikit-learn web application that computes an **ML Skin Health Score (0–100)**, generates **allergy-safe, conflict-free, budget-tiered AM/PM skincare routines**, analyzes product **INCI ingredient labels**, provides a **context-aware skincare assistant** (Gemini 2.5 Flash + Offline Knowledge Engine), and tracks daily adherence on an interactive dashboard.

## Key Features
- **ML Skin Health Scorer:** Scikit-learn RandomForestRegressor evaluating sleep, hydration, stress, sun exposure, SPF usage, and active skin concerns with transparent sub-scores (Hydration, Lifestyle, UV Defense, Barrier).
- **Strict Budget & Allergy-Safe Routine Builder:** Hard-blocks user allergies, enforces INR budget tiers (`Budget`, `Mid-Range`, `Premium`), separates AM-safe vs. PM-only actives (e.g., Retinol), and prevents conflicting active pairs.
- **Alias-Aware Ingredient Analyzer:** Covers 24 curated INCI ingredients & aliases (`BHA`, `AHA`, `Parfum`, `SLS`, `Sodium Hyaluronate`, etc.), flags allergies, comedogenic risks, and active clashes—and transparently reports unrecognized tokens instead of falsely marking them safe.
- **Virtual Skincare Assistant & Safety Guardrails:** Supports **Google Gemini 2.5 Flash** (via `.env` or top-bar **AI Mode** settings) with an automatic **Offline Knowledge Engine** fallback, plus hard medical red-flag and pregnancy safety guardrails.
- **Security & Crash Hardening:** Strict finite-number/type validation (`NaN`/`Infinity`/SQLi rejected with HTTP 400), 1 MB payload cap, per-IP chat rate limiting (HTTP 429), security headers (`X-Frame-Options`, `nosniff`, `no-store`), and unique-day streak tracking.

## Quick Start (Windows 11)
1. Double-click **`run_windows.bat`** (or run `py -m venv .venv`, `.\.venv\Scripts\Activate.ps1`, `pip install -r requirements.txt`, `python -m backend.app`).
2. Open **`http://127.0.0.1:5000`** in your browser.
3. *(Optional)* Copy `.env.example` to `.env` and add a free [Google AI Studio](https://aistudio.google.com/apikey) key—or click **AI Mode** in the top-right navbar.

## Running Automated Edge-Case Tests
With the Flask server running on port 5000, execute:
```powershell
python test_skiniq_edge_cases.py

