"""Domain scenarios for the GitHub-language models: parsing an issue URL into an IssueRef."""

import pytest

from tests.dsl import Scenario, given, then, when


def test_when_an_issue_url_is_parsed_back_into_its_ref(scenario: Scenario) -> None:
    given.an_issue_ref(scenario, repo="owner/python", number=42)
    when.the_url_is_parsed(scenario)
    then.the_original_ref_was_recovered(scenario)


@pytest.mark.parametrize("number", [1, 7, 42, 1000])
def test_when_any_issue_number_round_trips(scenario: Scenario, number: int) -> None:
    given.an_issue_ref(scenario, repo="owner/python", number=number)
    when.the_url_is_parsed(scenario)
    then.the_original_ref_was_recovered(scenario)


def test_when_a_parsed_ref_carries_the_typed_repo_and_number(scenario: Scenario) -> None:
    given.a_url(scenario, url="https://github.com/owner/terraform/issues/7")
    when.the_url_is_parsed(scenario)
    then.the_parsed_ref_was(scenario, repo="owner/terraform", number=7)


def test_when_a_pr_url_is_parsed(scenario: Scenario) -> None:
    given.a_url(scenario, url="https://github.com/owner/python/pull/42")
    when.the_url_is_parsed(scenario)
    then.no_issue_ref_was_parsed(scenario)


def test_when_a_bare_short_ref_is_parsed(scenario: Scenario) -> None:
    given.a_url(scenario, url="owner/python#42")
    when.the_url_is_parsed(scenario)
    then.no_issue_ref_was_parsed(scenario)


def test_when_an_issue_url_has_a_trailing_slash(scenario: Scenario) -> None:
    given.a_url(scenario, url="https://github.com/owner/python/issues/42/")
    when.the_url_is_parsed(scenario)
    then.no_issue_ref_was_parsed(scenario)


def test_when_an_issue_url_has_a_trailing_space(scenario: Scenario) -> None:
    given.a_url(scenario, url="https://github.com/owner/python/issues/42 ")
    when.the_url_is_parsed(scenario)
    then.no_issue_ref_was_parsed(scenario)
