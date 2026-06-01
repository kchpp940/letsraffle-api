def normalize_email(email: str) -> str:
    if not email:
        return ""
    return email.strip().lower()


def is_duplicate_email(email_list, target_email: str) -> bool:
    normalized_target = normalize_email(target_email)
    return any(normalize_email(e) == normalized_target for e in email_list)


def deduplicate_emails_by_key(items, email_key: str = "email"):
    seen = set()
    result = []
    for item in items:
        normalized_email = normalize_email(getattr(item, email_key) if hasattr(item, email_key) else item[email_key])
        if normalized_email not in seen:
            seen.add(normalized_email)
            result.append(item)
    return result
