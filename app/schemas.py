"""
Data shapes (schemas) for the complaint classifier.

Two models on purpose:
  1. LLMClassification  -> what Gemini must return (its opinion)
  2. ClassificationResult -> final API output (our code adds the decision)
"""
from typing import List, Literal

from pydantic import BaseModel, Field


# ---------- 1. What Gemini must return ----------
class LLMClassification(BaseModel):
    is_complaint: bool = Field(
        description="False only if the message describes no problem at all (greeting, thanks, small talk, test message)"
    )
    detected_language: str = Field(
        description="Main language of the complaint, e.g. English, Hindi, Marathi, Hinglish (Hindi+English), Marathi+English"
    )
    is_mixed_language: bool = Field(
        description="True if the complaint mixes two or more languages or scripts"
    )
    primary_category: str = Field(
        description="The single best-matching category name, exactly as listed"
    )
    secondary_categories: List[str] = Field(
        description="Other categories that ALSO clearly apply. Empty list if none."
    )
    issue_summary: str = Field(
        description="One short English sentence describing the customer's actual problem"
    )
    confidence: float = Field(
        description="How sure you are about primary_category, from 0.0 to 1.0"
    )
    sentiment: Literal["Positive", "Negative", "Neutral"]
    reasoning: str = Field(
        description="One short sentence explaining why this category was chosen"
    )


# ---------- 2. What our API receives ----------
class ComplaintRequest(BaseModel):
    text: str = Field(min_length=1, description="The customer complaint, in any language")


class BatchComplaintRequest(BaseModel):
    complaints: List[str] = Field(min_length=1, description="List of complaint texts")


# ---------- 3. What our API returns (final result) ----------
class ClassificationResult(BaseModel):
    complaint_text: str
    detected_language: str
    is_mixed_language: bool
    primary_category: str
    secondary_categories: List[str]
    issue_summary: str
    confidence: float
    sentiment: Literal["Positive", "Negative", "Neutral"]
    status: Literal["auto_classified", "needs_manual_review", "not_a_complaint"]
    reviewed_by_agent: bool = Field(
    description="True if the low-confidence reviewer step was run"
    )
    reasoning: str
    message: str = Field(
        description="Customer-facing reply text for this outcome (from categories.yaml)"
    )