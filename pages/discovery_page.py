"""Contact Discovery page (PATH-01, PATH-03) — two-stage, session-state-driven
Find Contacts -> Enrich & Continue flow.

Composes discovery/logic.py (free-text -> filter translation, has_email
pre-filter, cost estimate), apollo/client.py (search_people,
enrich_candidates), db/prospects.py (dedup_filter, insert_enriched,
update_draft), and personalization/ (build_opening_line, assemble_email) into
the teammate-facing vertical slice per 02-UI-SPEC.md and 03-UI-SPEC.md.

Two distinct stages (D-06): "Find Contacts" is free and only shows a count +
cost estimate (D-07) — no contact table until "Enrich & Continue" (which
spends credits) succeeds. Results persist in st.session_state across reruns
so the count/cost banner and the results table stay visible on screen after
their respective button click.

Draft generation runs after "Enrich & Continue" and stays on this page until
"Approve and open review". That button is the first write to the shared
database, then it opens the Review Queue on the same path. A per-contact
Claude Haiku opening line (grounded only in Apollo's title/company, D-06)
plus the path-specific template body is shown in a collapsed "View draft"
expander.

Every external call (search_people, enrich_candidates, dedup_filter,
insert_enriched, the Claude Haiku personalization loop) is wrapped in
try/except so an unexpected exception renders a plain-language st.error/
st.warning banner instead of a Streamlit traceback, matching
pages/health_page.py's established convention. This page never hard-stops
on a failure — inputs and both buttons must stay usable so the teammate can
retry (UI-SPEC Stage table; contrast with health_page.py's D-01 hard block,
which does not apply to this page).

NEVER log or print the api_key (T-02-04) or the ANTHROPIC_API_KEY.
"""
from __future__ import annotations

import streamlit as st

from apollo.client import enrich_candidates, find_school_ids, search_people
from db.prospects import dedup_filter, insert_enriched, update_draft
from discovery.logic import (
    CONTACT_CAP,
    PATH_CONFIG,
    PATH_OPTIONS,
    SENIORITY_OPTIONS,
    build_search_filters,
    company_query,
    cost_estimate,
    filter_has_email,
    rank_by_title,
    to_filter_list,
)
from personalization.generator import (
    build_opening_line,
    make_client,
    should_warn_fallback_rate,
)
from personalization.templates import assemble_email

st.title("Contact Discovery")
st.caption(
    "Pick a path, name the companies and the role, and we'll find verified "
    "contacts."
)

# Read once; never re-validate here — app.py/health_page.py's boot-time gate
# already guarantees a valid key by the time this page runs.
apollo_key = st.secrets.get("APOLLO_API_KEY")
anthropic_key = st.secrets.get("ANTHROPIC_API_KEY")

if "find_result" not in st.session_state:
    st.session_state.find_result = None  # None = not yet searched this session
if "enrich_result" not in st.session_state:
    st.session_state.enrich_result = None
if "draft_result" not in st.session_state:
    st.session_state.draft_result = None

selected_path = st.selectbox(
    "Outreach path", PATH_OPTIONS, index=None, placeholder="Select an outreach path..."
)
companies_text = st.text_input(
    "Companies",
    placeholder="e.g. Amazon, Microsoft, Apple, Google",
)
industry_text = st.text_input(
    "Industry keywords",
    placeholder="Optional. e.g. software, fintech. Leave blank if you named companies.",
)
target_role = st.text_input(
    "Target role", placeholder="e.g. Head of Product, VP of Engineering"
)
location_text = st.text_input(
    "Location",
    placeholder="Optional. e.g. Seattle",
)
seniority_labels = st.multiselect(
    "Seniority",
    list(SENIORITY_OPTIONS),
    placeholder="Optional. Leave blank for any level.",
)
school_text = st.text_input(
    "School",
    placeholder="Optional. e.g. University of Washington",
)
st.caption(
    "Results are ordered by how closely the job title matches what you typed. "
    "A company with no one in that role is skipped. Location is where the "
    "person is based. School keeps people who attended that school. Leave it "
    "blank to include every school. Apollo cannot filter by LinkedIn connection."
)

find_disabled = not selected_path or not (
    companies_text.strip() or industry_text.strip() or target_role.strip()
)

if st.button(
    "Find Contacts",
    type="primary",
    icon=":material/manage_search:",
    disabled=find_disabled,
):
    # Re-searching always discards any prior search/enrichment/draft result
    # (no separate "New Search" control needed per UI-SPEC).
    st.session_state.enrich_result = None
    st.session_state.draft_result = None
    with st.spinner("Searching Apollo for matching contacts..."):
        try:
            person_titles, org_keyword_tags = build_search_filters(
                industry_text, target_role
            )
            locations = to_filter_list(location_text)
            seniorities = [SENIORITY_OPTIONS[label] for label in seniority_labels]
            companies = to_filter_list(companies_text)
            schools = to_filter_list(school_text)
            school_ids = None
            message = "OK"
            if schools:
                school_ids, message = find_school_ids(apollo_key, schools)
            if schools and school_ids is None:
                people = None
            elif companies:
                groups: list[list[dict]] = []
                message = "OK"
                failures = 0
                for company in companies:
                    kind, value = company_query(company)
                    batch, batch_message = search_people(
                        apollo_key,
                        person_titles,
                        person_locations=locations,
                        organization_domains=value if kind == "domains" else None,
                        organization_name=value if kind == "name" else None,
                        person_seniorities=seniorities,
                        person_education_school_ids=school_ids,
                        per_page=100,
                    )
                    if batch is None:
                        failures += 1
                        message = batch_message
                        groups.append([])
                    else:
                        groups.append(filter_has_email(batch))
                if failures == len(companies):
                    people = None
                else:
                    people = [person for group in groups for person in group]
                    message = "OK"
            else:
                people, message = search_people(
                    apollo_key,
                    person_titles,
                    org_keyword_tags,
                    person_locations=locations,
                    person_seniorities=seniorities,
                    person_education_school_ids=school_ids,
                )
        except Exception:
            people, message = (
                None,
                "Contact search failed — check your internet connection and try again.",
            )

        if people is None:
            st.session_state.find_result = {"error": message}
        else:
            try:
                candidates = filter_has_email(people)  # DISC-02
                candidates = dedup_filter(candidates)  # DEDUP-02
                candidates = rank_by_title(candidates, person_titles)
            except Exception:
                candidates = None

            if candidates is None:
                st.session_state.find_result = {
                    "error": "Contact search failed — check your internet connection and try again."
                }
            else:
                matched = len(candidates)
                capped_candidates = candidates[:CONTACT_CAP]
                cost = cost_estimate(capped_candidates)  # computed LAST (Pitfall 4)
                st.session_state.find_result = {
                    "error": None,
                    "matched": matched,
                    "cost": cost,
                    "candidates": capped_candidates,
                }

find_result = st.session_state.find_result

if find_result is not None:
    if find_result["error"]:
        st.error(find_result["error"], icon=":material/cancel:")
    elif find_result["matched"] == 0:
        # D-12: zero results is never a failure — no credits were spent,
        # inputs stay editable, plain st.info only.
        st.info(
            "No new contacts found — try different search terms.",
            icon=":material/search_off:",
        )
    else:
        matched = find_result["matched"]
        if matched > CONTACT_CAP:
            st.info(
                f"Found {matched} new contacts — keeping {CONTACT_CAP}. "
                f"Enriching will use up to {CONTACT_CAP} credits.",
                icon=":material/manage_search:",
            )
        else:
            plural = "" if matched == 1 else "s"
            st.info(
                f"Found {matched} new contact{plural} — enriching will use up to "
                f"{matched} credit{plural}.",
                icon=":material/manage_search:",
            )

        if st.button("Enrich & Continue", type="primary", icon=":material/bolt:"):
            with st.spinner("Enriching contacts with verified emails..."):
                try:
                    matches, message = enrich_candidates(
                        apollo_key, find_result["candidates"]
                    )
                except Exception:
                    matches, message = (
                        None,
                        "Contact enrichment failed — check your internet connection and try again.",
                    )

                if matches is None:
                    st.session_state.enrich_result = {"error": message, "rows": None}
                    st.session_state.draft_result = None
                else:
                    path_label = "Client Sourcing"
                    slug = PATH_CONFIG[path_label]["slug"]
                    st.session_state.enrich_result = {
                        "error": None,
                        "rows": matches,
                    }
                    # Drafts stay in the browser until Approve. Nothing is
                    # written to Supabase here, so a search can still return
                    # these people if this batch is abandoned.
                    try:
                        total = len(matches)
                        progress_placeholder = st.empty()
                        progress_placeholder.progress(
                            0, text=f"Personalizing drafts... 0/{total}"
                        )

                        client = make_client(anthropic_key)
                        draft_rows = []
                        fallback_count = 0

                        for i, match in enumerate(matches):
                            title = match.get("title")
                            company = (
                                match.get("organization") or {}
                            ).get("name") or ""
                            first_name = match.get("first_name") or ""

                            opening_line, source = build_opening_line(
                                client, title, company, slug
                            )
                            if source == "fallback":
                                fallback_count += 1

                            subject, body = assemble_email(
                                slug, first_name, company, opening_line
                            )

                            draft_rows.append(
                                {
                                    "name": match.get("name"),
                                    "company": company,
                                    "subject": subject,
                                    "body": body,
                                    "source": source,
                                    "person_id": match.get("id"),
                                    "opening_line": opening_line,
                                    "first_name": first_name,
                                }
                            )

                            progress_placeholder.progress(
                                (i + 1) / total,
                                text=f"Personalizing drafts... {i + 1}/{total}",
                            )

                        progress_placeholder.empty()
                        st.session_state.draft_result = {
                            "error": None,
                            "rows": draft_rows,
                            "fallback_count": fallback_count,
                            "total": total,
                            "slug": slug,
                            "path_label": path_label,
                        }
                    except Exception:
                        st.session_state.draft_result = {
                            "error": "Draft personalization failed unexpectedly — click Enrich & Continue again to retry.",
                            "rows": None,
                        }

    enrich_result = st.session_state.enrich_result

    if enrich_result is not None:
        if enrich_result["error"]:
            st.error(enrich_result["error"], icon=":material/cancel:")
        elif enrich_result["rows"]:
            rows = enrich_result["rows"]
            count = len(rows)
            plural = "" if count == 1 else "s"
            st.success(
                f"Enrichment complete — {count} contact{plural} ready. "
                "Nothing is saved until you approve.",
                icon=":material/check_circle:",
            )

            draft_result = st.session_state.draft_result

            if (
                draft_result is not None
                and not draft_result.get("error")
                and should_warn_fallback_rate(
                    draft_result.get("fallback_count", 0),
                    draft_result.get("total", 0),
                )
            ):
                st.warning(
                    "AI personalization is unavailable right now — drafts are using generic openers.",
                    icon=":material/error:",
                )

            table_rows = [
                {
                    "Name": match.get("name"),
                    "Company": (match.get("organization") or {}).get("name"),
                    "Title": match.get("title"),
                    "Email": match.get("email"),
                    "LinkedIn": match.get("linkedin_url"),
                }
                for match in rows
            ]
            st.dataframe(
                table_rows,
                column_config={
                    "LinkedIn": st.column_config.LinkColumn("LinkedIn"),
                },
            )

            if draft_result is not None:
                if draft_result.get("error"):
                    st.error(draft_result["error"], icon=":material/cancel:")
                else:
                    st.divider()
                    st.subheader("Email Drafts")
                    for draft in draft_result["rows"]:
                        with st.expander(
                            f"View draft — {draft['name']} ({draft['company']})",
                            icon=":material/mail:",
                            expanded=False,
                        ):
                            full_text = (
                                f"Subject: {draft['subject']}\n\n{draft['body']}"
                            )
                            st.code(full_text, language=None)

                    path_label = draft_result.get("path_label") or "Client Sourcing"
                    already_saved = bool(draft_result.get("saved"))
                    st.caption(
                        "These people are not in the shared list yet. "
                        f"Approve saves them and opens the Review Queue on {path_label}. "
                        "No email is sent from this button."
                        if not already_saved
                        else "These people are already saved. Open the Review Queue to continue."
                    )
                    if st.button(
                        "Open review" if already_saved else "Approve and open review",
                        type="primary",
                        icon=":material/fact_check:",
                    ):
                        saved = already_saved
                        if not saved:
                            try:
                                insert_enriched(
                                    [row for row in rows if isinstance(row, dict)],
                                    path=draft_result.get("slug") or "client_sourcing",
                                )
                                for draft in draft_result["rows"]:
                                    if not draft.get("person_id"):
                                        continue
                                    update_draft(
                                        draft["person_id"],
                                        draft["opening_line"],
                                        draft["source"],
                                        first_name=draft.get("first_name"),
                                    )
                                draft_result["saved"] = True
                                st.session_state.pending_review_path = path_label
                                saved = True
                            except Exception as exc:
                                st.error(
                                    f"Couldn't save these contacts — {exc}",
                                    icon=":material/cancel:",
                                )
                        if saved:
                            st.session_state.pending_review_path = path_label
                            try:
                                st.switch_page("pages/review_queue_page.py")
                            except Exception:
                                st.error(
                                    "These people are saved. Open Review Queue from the left menu.",
                                    icon=":material/cancel:",
                                )
