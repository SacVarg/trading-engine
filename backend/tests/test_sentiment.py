from app.sentiment import _headline_score


def test_headline_lexicon_distinguishes_positive_and_negative():
    assert _headline_score("Company beats estimates with strong profit growth") > 0
    assert _headline_score("Fraud probe and downgrade after record losses") < 0
    assert _headline_score("Company announces quarterly results") == 0
