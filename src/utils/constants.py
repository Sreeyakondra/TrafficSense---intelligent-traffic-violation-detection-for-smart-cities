VIOLATION_TYPES = {
    "RIDER_NO_HELMET": "rider_no_helmet",
    "PILLION_NO_HELMET": "pillion_no_helmet",
    "SIGNAL_JUMP": "signal_jump"
}

def get_violation_display_name(violation_type: str) -> str:
    mapping = {
        "rider_no_helmet": "Rider No Helmet",
        "pillion_no_helmet": "Pillion No Helmet",
        "signal_jump": "Signal Jump"
    }
    return mapping.get(violation_type, violation_type)
