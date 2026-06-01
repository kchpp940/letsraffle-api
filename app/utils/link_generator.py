"""
Invite code generator utility for creating unique, fun invite codes
"""

import random


def generate_invite_code() -> str:
    """
    Generate a fun, memorable invite code using word combinations.
    Format: adjective-noun-number (e.g., jolly-reindeer-742)
    
    Note: This function only generates the code without checking for uniqueness.
    Uniqueness should be enforced by database unique constraints and handled
    with retry logic at the service layer.
    
    Returns:
        Invite code string
    """
    adjectives = [
        "jolly", "merry", "festive", "bright", "shiny", "sparkly",
        "cheerful", "happy", "cozy", "magical", "snowy", "frosty",
        "gleaming", "twinkling", "radiant", "dazzling", "glowing", "beaming"
    ]

    nouns = [
        "reindeer", "snowman", "gift", "star", "bell", "tree",
        "santa", "elf", "candy", "sleigh", "angel", "wreath",
        "snowflake", "gingerbread", "stocking", "ornament", "mistletoe", "carol"
    ]

    adj = random.choice(adjectives)
    noun = random.choice(nouns)
    num = random.randint(100, 999)

    return f"{adj}-{noun}-{num}"


def build_invite_link(invite_code: str) -> str:
    """
    Build a full invite URL from an invite code.
    
    Uses the FRONTEND_URL setting to construct the link that participants
    can open in a browser to join the draw.
    
    Args:
        invite_code: The unique invite code string persisted in the database
        
    Returns:
        Full invite URL string (e.g. https://example.com/join/jolly-reindeer-742)
    """
    from app.config.settings import settings

    return f"{settings.frontend_url}/join/{invite_code}"
