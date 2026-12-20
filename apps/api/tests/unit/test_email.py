from app.core.config import Settings
from app.integrations.email import Email, render_email
from app.modules.auth.tasks import account_exists_email


def test_the_text_and_html_versions_carry_the_same_content(offline_settings: Settings) -> None:
    message = render_email(
        offline_settings, account_exists_email(offline_settings, "ada@example.com")
    )

    assert message["To"] == "ada@example.com"
    assert message["From"] == "App <hello@example.com>"
    for kind in ("plain", "html"):
        part = message.get_body((kind,))
        assert part is not None
        content = part.get_content()
        assert "already has an account" in content
        assert "http://test/login" in content


def test_names_cannot_inject_markup(offline_settings: Settings) -> None:
    email = Email(
        to="ada@example.com",
        subject="Hello",
        paragraphs=("Hi <img src=x onerror=alert(1)>,",),
        action_label="Open",
        action_url="http://test/#token=abc",
        footnote="Bye",
    )

    html = render_email(offline_settings, email).get_body(("html",))

    assert html is not None
    assert "<img" not in html.get_content()
