"""Pure, network-free discovery transforms for the Find Contacts stage.

No `requests`, no live Apollo, no AI normalization — every function here is a
deterministic transform over already-fetched data or plain free-text strings
(DISC-01, DISC-02, DISC-04, PATH-02). Path selection (PATH_OPTIONS/PATH_CONFIG)
determines only the downstream Apollo sequence slug, never the search filters
themselves — build_search_filters intentionally takes no path argument.
"""
from __future__ import annotations

CONTACT_CAP = 20

# Exact labels/order per 02-UI-SPEC.md Copywriting Contract (PATH-01 source of truth).
PATH_OPTIONS = [
    "Club Sponsorship",
    "Productthon Sponsorship",
    "Client Sourcing",
]

# Path selection changes only the downstream slug (sequence/template lookup),
# never the search filters (PATH-02, D-01).
PATH_CONFIG = {
    "Club Sponsorship": {"slug": "club_sponsorship"},
    "Productthon Sponsorship": {"slug": "productthon"},
    "Client Sourcing": {"slug": "client_sourcing"},
}

# Labels shown in the discovery form, mapped to Apollo's person_seniorities values.
SENIORITY_OPTIONS = {
    "Director": "director",
    "VP": "vp",
    "Head": "head",
    "C-suite": "c_suite",
    "Manager": "manager",
    "Founder": "founder",
}


def to_filter_list(free_text: str) -> list[str]:
    """Split comma-separated free text into a list of literal keyword strings.

    No AI normalization (D-04) — a straight split-and-strip only. Empty or
    whitespace-only input returns an empty list; a single phrase (no comma)
    returns a one-element list.
    """
    if not free_text or not free_text.strip():
        return []
    return [part.strip() for part in free_text.split(",") if part.strip()]


def build_search_filters(
    company_type: str, target_role: str
) -> tuple[list[str], list[str]]:
    """Translate free text into (person_titles, org_keyword_tags).

    Takes NO path argument — path selection never affects search filters
    (DISC-01/PATH-02, D-01). person_titles derives from target_role,
    org_keyword_tags derives from an industry-keyword field, not from a
    list of specific company names.
    """
    person_titles = to_filter_list(target_role)
    org_keyword_tags = to_filter_list(company_type)
    return person_titles, org_keyword_tags


def company_query(company: str) -> tuple[str, list[str] | str]:
    """Turn one company entry into an Apollo company constraint.

    A single word such as "Apple" is searched by the domain apple.com, which
    Apollo matches to that employer. A name with spaces is searched by
    organization name. A value that already looks like a domain is used as-is.
    """
    company = company.strip()
    if "." in company and " " not in company:
        domain = company.lower().removeprefix("www.")
        return "domains", [domain]
    if " " not in company:
        slug = "".join(ch for ch in company.lower() if ch.isalnum())
        return "domains", [f"{slug}.com"]
    return "name", company


# Short names teammates type for the schools this org actually searches.
SCHOOL_ALIASES = {
    "uw": "University of Washington",
    "udub": "University of Washington",
}


def school_search_name(school: str) -> str:
    """Expand a short school nickname to the name Apollo has on file."""
    cleaned = school.strip()
    return SCHOOL_ALIASES.get(cleaned.lower(), cleaned)


def pick_school_id(organizations: list[dict], school: str) -> str | None:
    """Return the Apollo id whose organization name matches the school exactly.

    A search for "University of Washington" also returns the medical school
    and other campuses. Only the exact name is the alumni filter.
    """
    wanted = school_search_name(school).lower()
    for organization in organizations:
        name = (organization.get("name") or "").strip().lower()
        if name == wanted and organization.get("id"):
            return organization["id"]
    return None


def interleave_people(groups: list[list[dict]], cap: int) -> tuple[list[dict], int]:
    """Round-robin people across company result groups, then cap the list.

    Apollo returns one company's employees in a clump when several companies
    are searched together. Taking turns across the per-company groups keeps
    one employer from filling the batch. Duplicate person ids are skipped.
    Returns (capped_people, total_unique_before_cap).
    """
    seen: set[str] = set()
    unique_groups: list[list[dict]] = []
    total = 0
    for group in groups:
        kept = []
        for person in group:
            person_id = person.get("id")
            if person_id and person_id in seen:
                continue
            if person_id:
                seen.add(person_id)
            kept.append(person)
            total += 1
        unique_groups.append(kept)

    mixed: list[dict] = []
    index = 0
    while len(mixed) < cap and any(unique_groups):
        if index >= len(unique_groups):
            index = 0
        if unique_groups[index]:
            mixed.append(unique_groups[index].pop(0))
        else:
            unique_groups.pop(index)
            continue
        index += 1
    return mixed, total


def title_match_score(title: str | None, requested: list[str]) -> int:
    """Score how closely a person's title matches the titles the user typed.

    3 is an exact match, 2 means the requested title appears inside the
    person's title ("Senior Product Manager" matches "Product Manager"),
    and 0 means it does not match. Sharing a single word, such as "Product"
    in "Product Designer", is not a match.
    """
    if not requested:
        return 1
    if not title or not title.strip():
        return 0
    title_norm = title.lower()
    best = 0
    for req in requested:
        req_norm = req.lower().strip()
        if not req_norm:
            continue
        if title_norm == req_norm:
            best = max(best, 3)
        elif req_norm in title_norm:
            best = max(best, 2)
    return best


def rank_by_title(people: list[dict], requested_titles: list[str]) -> list[dict]:
    """Keep people whose title matches the request, best matches first.

    With no requested titles, the list is returned unchanged. Otherwise
    people Apollo returned under a loose title, such as a product designer
    when the request was product manager, are removed.
    """
    if not requested_titles:
        return list(people)
    ranked = [person for person in people if title_match_score(person.get("title"), requested_titles) > 0]
    ranked.sort(
        key=lambda person: title_match_score(person.get("title"), requested_titles),
        reverse=True,
    )
    return ranked


def filter_has_email(people: list[dict]) -> list[dict]:
    """Keep only candidates with a truthy has_email field (DISC-02).

    A candidate missing the key entirely is dropped, not crashed on —
    defensive `.get()` per the Assumptions A1 degradation rule.

    CONFIRMED (02-03 live human-verify, 2026-09-11): a real
    `mixed_people/api_search` response carries `has_email` as a boolean on
    every person, exactly as assumed — no field-name mismatch found here.
    """
    return [p for p in people if p.get("has_email")]


def cost_estimate(candidates: list[dict]) -> int:
    """Local-only cost estimate: min(len(candidates), CONTACT_CAP).

    No api_key/network argument — no Apollo call is made (DISC-04/D-05).
    Must be called strictly after the has_email and dedup filters have
    already run (Pitfall 4) so the count reflects final, post-filter
    candidates, not the raw search result count.
    """
    return min(len(candidates), CONTACT_CAP)
