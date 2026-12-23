from datetime import datetime, timezone
from flask_sqlalchemy import SQLAlchemy

db = SQLAlchemy()


class SkinAssessment(db.Model):
    """Stores each skin profile assessment and computed Skin Health Score."""

    __tablename__ = "skin_assessments"

    id = db.Column(db.Integer, primary_key=True)
    skin_type = db.Column(db.String(32), nullable=False)
    concerns_csv = db.Column(db.String(255), default="", nullable=False)
    allergies_csv = db.Column(db.String(255), default="", nullable=False)
    budget_tier = db.Column(db.String(32), default="budget", nullable=False)
    overall_score = db.Column(db.Float, nullable=False)
    hydration_score = db.Column(db.Float, nullable=False)
    lifestyle_score = db.Column(db.Float, nullable=False)
    uv_score = db.Column(db.Float, nullable=False)
    barrier_score = db.Column(db.Float, nullable=False)
    estimated_kit_inr = db.Column(db.Integer, default=0, nullable=False)
    created_at = db.Column(
        db.DateTime(timezone=True),
        default=lambda: datetime.now(timezone.utc),
        nullable=False,
    )

    def to_dict(self) -> dict:
        return {
            "id": self.id,
            "skin_type": self.skin_type,
            "concerns": [c for c in self.concerns_csv.split(",") if c],
            "allergies": [a for a in self.allergies_csv.split(",") if a],
            "budget_tier": self.budget_tier,
            "overall_score": self.overall_score,
            "sub_scores": {
                "hydration": self.hydration_score,
                "lifestyle": self.lifestyle_score,
                "uv_defense": self.uv_score,
                "barrier": self.barrier_score,
            },
            "estimated_kit_inr": self.estimated_kit_inr,
            "created_at": self.created_at.isoformat() if self.created_at else None,
        }


class DailyCheckin(db.Model):
    """Tracks daily AM/PM routine adherence, water intake, and skin comfort."""

    __tablename__ = "daily_checkins"

    id = db.Column(db.Integer, primary_key=True)
    am_done = db.Column(db.Boolean, default=False, nullable=False)
    pm_done = db.Column(db.Boolean, default=False, nullable=False)
    spf_applied = db.Column(db.Boolean, default=False, nullable=False)
    water_liters = db.Column(db.Float, default=2.0, nullable=False)
    skin_feeling = db.Column(db.String(32), default="balanced", nullable=False)
    notes = db.Column(db.String(255), default="", nullable=False)
    created_at = db.Column(
        db.DateTime(timezone=True),
        default=lambda: datetime.now(timezone.utc),
        nullable=False,
    )

    def to_dict(self) -> dict:
        return {
            "id": self.id,
            "am_done": self.am_done,
            "pm_done": self.pm_done,
            "spf_applied": self.spf_applied,
            "water_liters": self.water_liters,
            "skin_feeling": self.skin_feeling,
            "notes": self.notes,
            "created_at": self.created_at.isoformat() if self.created_at else None,
        }