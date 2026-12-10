from tests.dsl import Scenario, given, then, when


def test_when_an_issue_url_round_trips_back_to_its_ref(scenario: Scenario) -> None:
    given.an_issue_ref(scenario, repo="owner/python", number=42)
    when.the_url_is_parsed(scenario)
    then.the_original_ref_was_recovered(scenario)


def test_when_the_url_is_a_pull_request(scenario: Scenario) -> None:
    given.a_url_that_is_not_an_issue(scenario, text="https://github.com/owner/python/pull/42")
    when.the_url_is_parsed(scenario)
    then.no_ref_was_parsed(scenario)


def test_when_the_url_is_a_bare_short_ref(scenario: Scenario) -> None:
    given.a_url_that_is_not_an_issue(scenario, text="owner/python#42")
    when.the_url_is_parsed(scenario)
    then.no_ref_was_parsed(scenario)


def test_when_the_url_has_a_trailing_slash(scenario: Scenario) -> None:
    given.a_url_that_is_not_an_issue(scenario, text="https://github.com/owner/python/issues/42/")
    when.the_url_is_parsed(scenario)
    then.no_ref_was_parsed(scenario)


def test_when_the_url_has_a_trailing_space(scenario: Scenario) -> None:
    given.a_url_that_is_not_an_issue(scenario, text="https://github.com/owner/python/issues/42 ")
    when.the_url_is_parsed(scenario)
    then.no_ref_was_parsed(scenario)
