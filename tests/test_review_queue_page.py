"""Review Queue selection behavior.

Deselect all must clear every checked box. Streamlit restores widget values
from the browser on the same click, so the page replaces the checkbox keys
instead of writing False over the existing ones.
"""

_DRAFTS = [
    {
        "id": 1,
        "name": "Ada Lovelace",
        "first_name": "Ada",
        "last_name": "Lovelace",
        "company": "Acme",
        "company_domain": "acme.com",
        "email": "ada@acme.com",
        "title": "Product Manager",
        "path": "club_sponsorship",
        "opening_line": "Hello from Acme.",
    },
    {
        "id": 2,
        "name": "Grace Hopper",
        "first_name": "Grace",
        "last_name": "Hopper",
        "company": "Beta",
        "company_domain": "beta.com",
        "email": "grace@beta.com",
        "title": "Director",
        "path": "club_sponsorship",
        "opening_line": "Hello from Beta.",
    },
]


def test_deselect_all_clears_every_checkbox(monkeypatch):
    from streamlit.testing.v1 import AppTest

    monkeypatch.setattr(
        "db.prospects.get_drafted_by_path", lambda slug: list(_DRAFTS)
    )
    monkeypatch.setattr(
        "db.templates_store.get_template",
        lambda slug: ("Hello", "Hi {first_name}\n{opening_line}\n{company}"),
    )
    monkeypatch.setattr(
        "apollo.client.ensure_custom_field",
        lambda api_key, label="AI Opening Line": ("field-1", "OK"),
    )

    app = AppTest.from_file("pages/review_queue_page.py", default_timeout=30)
    app.run()

    assert not app.exception
    assert [box.value for box in app.checkbox] == [True, True]

    deselect = next(button for button in app.button if button.label == "Deselect all")
    app = deselect.click().run()

    assert not app.exception
    assert [box.value for box in app.checkbox] == [False, False]
    approve_labels = [button.label for button in app.button]
    assert "Approve Selected (0)" in approve_labels
