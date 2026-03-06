VIOLATION_TYPES = {
    "NO_HELMET": "no_helmet",
    "NO_HELMET_PILLION": "no_helmet_pillion",
    "SIGNAL_JUMP": "signal_jump"
}

def get_violation_display_name(violation_type: str) -> str:
    mapping = {
        "no_helmet": "No Helmet",
        "no_helmet_pillion": "No Helmet Pillion",
        "signal_jump": "Signal Jump"
    }
    return mapping.get(violation_type, violation_type)
