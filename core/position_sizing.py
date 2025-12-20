"""
Position Sizing Calculator for Arena Mode.
Implements confidence-weighted position sizing with minimum trade enforcement.
"""
from typing import Dict, Any, Tuple, Optional


MINIMUM_TRADE_PERCENT = 0.15
MINIMUM_TRADE_USD = 1500.0
MAXIMUM_TRADE_PERCENT = 0.35


def calculate_position_size(
    account_value: float,
    confidence: float,
    current_price: float,
    symbol: str
) -> Tuple[float, float, str]:
    """
    Calculate position size based on confidence and account value.
    
    Args:
        account_value: Total account value in USD
        confidence: AI confidence score (0.0 - 1.0)
        current_price: Current price of the asset
        symbol: Trading symbol
    
    Returns:
        Tuple of (quantity, notional_value, rejection_reason or None)
    """
    if confidence < 0.0 or confidence > 1.0:
        return 0.0, 0.0, f"Invalid confidence {confidence}. Must be between 0.0 and 1.0"
    
    min_notional = max(account_value * MINIMUM_TRADE_PERCENT, MINIMUM_TRADE_USD)
    max_notional = account_value * MAXIMUM_TRADE_PERCENT
    
    base_notional = account_value * confidence
    
    EPSILON = 0.001
    if base_notional < min_notional - EPSILON:
        min_confidence_needed = min_notional / account_value
        return 0.0, 0.0, f"Confidence {confidence:.2f} too low. Need {min_confidence_needed:.2f} to meet min trade size ${min_notional:.2f}"
    
    final_notional = min(base_notional, max_notional)
    
    if current_price <= 0:
        return 0.0, 0.0, f"Invalid price {current_price} for {symbol}"
    
    quantity = final_notional / current_price
    
    return quantity, final_notional, None


def validate_confidence(confidence: Any) -> Tuple[bool, float, str]:
    """
    Validate and normalize confidence value from LLM output.
    
    Returns:
        Tuple of (is_valid, normalized_confidence, error_message)
    """
    if confidence is None:
        return False, 0.0, "Missing required 'confidence' field in decision"
    
    try:
        conf_float = float(confidence)
    except (ValueError, TypeError):
        return False, 0.0, f"Invalid confidence value: {confidence}. Must be a number."
    
    if conf_float < 0.0 or conf_float > 1.0:
        return False, 0.0, f"Confidence {conf_float} out of range. Must be 0.0-1.0"
    
    return True, conf_float, ""


def get_sizing_summary(
    account_value: float,
    confidence: float,
    quantity: float,
    notional: float
) -> Dict[str, Any]:
    """
    Get a summary of the position sizing calculation for logging.
    """
    return {
        'account_value': round(account_value, 2),
        'confidence': round(confidence, 3),
        'computed_quantity': round(quantity, 8),
        'computed_notional': round(notional, 2),
        'position_pct': round((notional / account_value) * 100, 2) if account_value > 0 else 0,
        'min_threshold': round(max(account_value * MINIMUM_TRADE_PERCENT, MINIMUM_TRADE_USD), 2),
        'max_threshold': round(account_value * MAXIMUM_TRADE_PERCENT, 2)
    }
