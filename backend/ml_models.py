"""
ML Model Inference Module
=========================
Loads the active classifiers and exposes a uniform predict interface.
Models are loaded lazily on first use to keep startup fast.
"""

import os
import time
import logging
import inspect
import json
from typing import Optional
from pathlib import Path

import numpy as np

logger = logging.getLogger(__name__)

MODELS_DIR = Path(__file__).parent / "models"
DATA_DIR = Path(__file__).parent / "data"

LABEL_MAP = {
    0: "Electricity",
    1: "Food",
    2: "Healthcare",
    3: "Road & Transport",
    4: "Waste",
    5: "Water",
}
LABEL_LIST = [LABEL_MAP[i] for i in range(6)]
REVERSE_LABEL = {v: k for k, v in LABEL_MAP.items()}
REVIEW_CONFIDENCE_THRESHOLD = 0.5

# ── Singleton holders ───────────────────────────────────────────────
_ft_model = None
_ft_tokenizer = None
_lora_model = None
_lora_tokenizer = None
# ── Fine-tuned mDeBERTa ────────────────────────────────────────────
def _load_fine_tuned():
    global _ft_model, _ft_tokenizer
    if _ft_model is None:
        import torch
        from transformers import AutoModelForSequenceClassification, AutoTokenizer

        model_path = str(MODELS_DIR / "fine_tuned_mdeberta_grievance")
        logger.info("Loading fine-tuned mDeBERTa from %s", model_path)
        _ft_tokenizer = AutoTokenizer.from_pretrained(model_path)
        _ft_model = AutoModelForSequenceClassification.from_pretrained(model_path)
        _ft_model.eval()
    return _ft_model, _ft_tokenizer


def predict_fine_tuned(text: str) -> dict:
    import torch

    t0 = time.time()
    model, tokenizer = _load_fine_tuned()
    inputs = tokenizer(text, return_tensors="pt", truncation=True, max_length=512)
    with torch.no_grad():
        logits = model(**inputs).logits
    probs = torch.softmax(logits, dim=-1).squeeze().tolist()
    latency_ms = int((time.time() - t0) * 1000)

    pred_idx = int(np.argmax(probs))
    pred_label = LABEL_MAP[pred_idx]
    scores_dict = {LABEL_MAP[i]: round(p, 4) for i, p in enumerate(probs)}

    return {
        "modelKey": "fine_tuned",
        "modelName": "Fine-tuned mDeBERTa",
        "kind": "fine_tuned",
        "predictedCategory": pred_label,
        "confidence": round(probs[pred_idx], 4),
        "latencyMs": latency_ms,
        "latencyLabel": f"{latency_ms / 1000:.2f} s",
        "note": "Full fine-tune baseline.",
        "scores": scores_dict,
    }


def _load_compatible_lora_config(adapter_path: str):
    from peft import LoraConfig

    config_path = Path(adapter_path) / "adapter_config.json"
    with config_path.open(encoding="utf-8") as config_file:
        adapter_config = json.load(config_file)

    supported_parameters = set(inspect.signature(LoraConfig).parameters)
    config_arguments = {}
    unsupported_active = []
    for key, value in adapter_config.items():
        if key in supported_parameters:
            config_arguments[key] = value
            continue

        if key == "peft_version":
            continue
        if key == "qalora_group_size" and adapter_config.get("use_qalora") is False:
            continue
        if value is None or value is False or value == {} or value == []:
            continue
        unsupported_active.append(key)

    if unsupported_active:
        raise ValueError(
            "The installed PEFT version does not support active adapter options: "
            + ", ".join(sorted(unsupported_active))
        )

    return LoraConfig(**config_arguments)


# ── LoRA mDeBERTa (primary) ────────────────────────────────────────
def _load_lora():
    global _lora_model, _lora_tokenizer
    if _lora_model is None:
        import torch
        from transformers import AutoModelForSequenceClassification, AutoTokenizer
        from peft import PeftModel

        base_model_name = "MoritzLaurer/mDeBERTa-v3-base-mnli-xnli"
        adapter_path = str(MODELS_DIR / "mdeberta_lora_robust_model")
        logger.info("Loading LoRA adapter from %s onto base %s", adapter_path, base_model_name)

        _lora_tokenizer = AutoTokenizer.from_pretrained(adapter_path)

        base_model = AutoModelForSequenceClassification.from_pretrained(
            base_model_name,
            num_labels=6,
            ignore_mismatched_sizes=True,
        )
        adapter_config = _load_compatible_lora_config(adapter_path)
        _lora_model = PeftModel.from_pretrained(base_model, adapter_path, config=adapter_config)
        _lora_model = _lora_model.merge_and_unload()
        _lora_model.eval()
    return _lora_model, _lora_tokenizer


def predict_lora(text: str) -> dict:
    import torch

    t0 = time.time()
    model, tokenizer = _load_lora()
    inputs = tokenizer(text, return_tensors="pt", truncation=True, max_length=512)
    with torch.no_grad():
        logits = model(**inputs).logits
    probs = torch.softmax(logits, dim=-1).squeeze().tolist()
    latency_ms = int((time.time() - t0) * 1000)

    pred_idx = int(np.argmax(probs))
    pred_label = LABEL_MAP[pred_idx]
    scores_dict = {LABEL_MAP[i]: round(p, 4) for i, p in enumerate(probs)}

    return {
        "modelKey": "lora",
        "modelName": "LoRA mDeBERTa (ours)",
        "kind": "lora",
        "predictedCategory": pred_label,
        "confidence": round(probs[pred_idx], 4),
        "latencyMs": latency_ms,
        "latencyLabel": f"{latency_ms / 1000:.2f} s",
        "note": "Main model for Bangla & dialect script.",
        "scores": scores_dict,
    }


# ── Qwen via Groq (LLM) ────────────────────────────────────────────
def predict_qwen(text: str) -> dict:
    t0 = time.time()
    api_key = os.getenv("GROQ_API_KEY", "")

    if not api_key:
        return {
            "modelKey": "qwen",
            "modelName": "Qwen via Groq",
            "kind": "llm",
            "predictedCategory": "Water",
            "confidence": 0.0,
            "latencyMs": 0,
            "latencyLabel": "N/A",
            "note": "GROQ_API_KEY not set — skipped.",
            "scores": {},
            "error": "GROQ_API_KEY not configured",
        }

    try:
        from groq import Groq

        client = Groq(api_key=api_key)
        system_prompt = (
            "You are a civic complaint classifier for Bangladesh. "
            "Given a complaint text (in Bangla, Banglish, or English), classify it into exactly one of these categories:\n"
            "Water, Electricity, Waste, Road & Transport, Healthcare, Food\n\n"
            "Respond ONLY in this JSON format (no markdown, no extra text):\n"
            '{"category": "<one of the 6 categories>", "confidence": <0.0-1.0>, "reason": "<one-line explanation>"}'
        )

        response = client.chat.completions.create(
            model="qwen/qwen3.8-27b",
            messages=[
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": f"Classify this complaint:\n{text}"},
            ],
            temperature=0.1,
            max_tokens=200,
        )

        raw_text = response.choices[0].message.content.strip()
        # Remove <think>...</think> tags if present (Qwen reasoning)
        import re
        raw_text = re.sub(r"<think>.*?</think>", "", raw_text, flags=re.DOTALL).strip()

        latency_ms = int((time.time() - t0) * 1000)

        # Parse JSON response
        import json

        # Try to find JSON in the response
        json_match = re.search(r'\{[^}]+\}', raw_text)
        if json_match:
            parsed = json.loads(json_match.group())
        else:
            parsed = json.loads(raw_text)

        pred_label = parsed.get("category")
        if not isinstance(pred_label, str):
            raise ValueError("Qwen response did not contain a category.")
        # Validate category
        if pred_label not in LABEL_LIST:
            # Try fuzzy match
            for valid in LABEL_LIST:
                if valid.lower() in pred_label.lower() or pred_label.lower() in valid.lower():
                    pred_label = valid
                    break
            else:
                raise ValueError(f"Qwen returned an unknown category: {pred_label}")

        confidence = float(parsed.get("confidence", 0.85))
        if not 0 <= confidence <= 1:
            raise ValueError("Qwen returned a confidence outside the 0-1 range.")
        reason = parsed.get("reason", "LLM classification.")

        return {
            "modelKey": "qwen",
            "modelName": "Qwen via Groq",
            "kind": "llm",
            "predictedCategory": pred_label,
            "confidence": round(confidence, 4),
            "confidenceLabel": "match",
            "latencyMs": latency_ms,
            "latencyLabel": f"{latency_ms / 1000:.1f} s",
            "note": reason,
            "scores": {},
        }
    except Exception as e:
        latency_ms = int((time.time() - t0) * 1000)
        logger.error("Qwen prediction failed: %s", e)
        return {
            "modelKey": "qwen",
            "modelName": "Qwen via Groq",
            "kind": "llm",
            "predictedCategory": "Water",
            "confidence": 0.0,
            "latencyMs": latency_ms,
            "latencyLabel": f"{latency_ms / 1000:.1f} s",
            "note": f"Error: {str(e)[:100]}",
            "scores": {},
            "error": str(e)[:200],
        }


# ── Unified interface ───────────────────────────────────────────────
MODEL_PREDICTORS = {
    "fine_tuned": predict_fine_tuned,
    "lora": predict_lora,
    "qwen": predict_qwen,
}


def predict_all(text: str, model_keys: Optional[list[str]] = None) -> list[dict]:
    """Run all (or selected) classifiers on the given text."""
    keys = model_keys or list(MODEL_PREDICTORS.keys())
    results = []
    for key in keys:
        if key in MODEL_PREDICTORS:
            try:
                result = MODEL_PREDICTORS[key](text)
                results.append(result)
            except Exception as e:
                logger.error("Model %s failed: %s", key, e)
                results.append({
                    "modelKey": key,
                    "modelName": key,
                    "kind": key,
                    "predictedCategory": "Water",
                    "confidence": 0.0,
                    "latencyMs": 0,
                    "latencyLabel": "N/A",
                    "note": f"Error: {str(e)[:100]}",
                    "scores": {},
                    "error": str(e)[:200],
                })
    return results


def determine_primary_category(predictions: list[dict]) -> dict:
    """
    Choose the highest-confidence successful prediction across the active models.
    Any disagreement remains flagged for human review.
    """
    available_predictions = []
    for prediction in predictions:
        if prediction.get("error") or prediction.get("predictedCategory") not in LABEL_LIST:
            continue
        try:
            confidence = float(prediction["confidence"])
        except (KeyError, TypeError, ValueError):
            continue
        if not np.isfinite(confidence) or not 0 <= confidence <= 1:
            continue
        available_predictions.append({**prediction, "confidence": confidence})

    if not available_predictions:
        return {
            "category": "Water",
            "confidence": 0.0,
            "reason": "No classifiers were available to make a prediction.",
            "needsReview": True,
            "error": "All classifiers failed or were unavailable.",
        }

    primary = max(available_predictions, key=lambda prediction: prediction["confidence"])
    predictions_by_model = {prediction["modelKey"]: prediction for prediction in available_predictions}
    fine_tuned_pred = predictions_by_model.get("fine_tuned")
    lora_pred = predictions_by_model.get("lora")
    qwen_pred = predictions_by_model.get("qwen")
    categories = {prediction["predictedCategory"] for prediction in available_predictions}
    needs_review = len(available_predictions) < len(MODEL_PREDICTORS)
    reason = primary.get("note", "")

    if len(categories) > 1:
        needs_review = True

    if primary["confidence"] < REVIEW_CONFIDENCE_THRESHOLD:
        needs_review = True

    return {
        "category": primary["predictedCategory"],
        "confidence": primary["confidence"],
        "reason": reason,
        "needsReview": needs_review,
        "fineTunedPred": fine_tuned_pred["predictedCategory"] if fine_tuned_pred else None,
        "fineTunedConf": fine_tuned_pred["confidence"] if fine_tuned_pred else None,
        "loraPred": lora_pred["predictedCategory"] if lora_pred else None,
        "loraConf": lora_pred["confidence"] if lora_pred else None,
        "qwenPred": qwen_pred["predictedCategory"] if qwen_pred else None,
        "qwenConf": qwen_pred["confidence"] if qwen_pred else None,
    }
