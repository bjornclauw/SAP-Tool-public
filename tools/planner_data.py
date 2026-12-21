"""Dependency-free Planner vocabulary shared by data and UI code."""

PLANNER_TEAMS = [
    "WP-M-E", "WP-M-J", "WP-M-N", "WP-S", "WP-E-J",
    "EX-BELT", "EX-BELTZ", "EX-KV", "EX-VERM", "WP-G",
]
PLANNER_USTATUS = ["10CR", "20WA", "30PR", "40WM", "50RS", "60RE", "70IE", "80EV"]

# Planner drag actions around the general backlog. Empty string = no change.
GENERAL_STATUS_FLOW_KEYS = ("team_backlog", "day", "rail")
DEFAULT_GENERAL_STATUS_FLOW = {
    "team_backlog": "50RS",
    "day": "60RE",
    "rail": "10CR",
}
