"""Checks of the tailnet policy in docs/private-network.md, which the owner pastes into the Tailscale admin console.

The policy is HuJSON: JSON with comments and trailing commas. It is read from the first json block in the document
that has a "tagOwners" key, so a change to the policy in the document that opens more than Franca's HTTPS port fails
here before the owner pastes it.
"""

import json
import re
from pathlib import Path
from typing import Any

import pytest

DOC = Path(__file__).resolve().parents[2] / "docs" / "private-network.md"
FRANCA_TAG = "tag:franca"
HTTPS_ONLY = ["tcp:443"]
# Ports of the PC and the bundle that are not for the tailnet: SSH, plain HTTP, Caddy's loopback port and Gatus.
OTHER_PORTS = {22, 80, 8080, 8081}
PLACEHOLDER_DOMAIN = "@example.com"
# The policy in the document is fixed text, so its grants are checked whole: any other selector that reaches franca,
# such as autogroup:tagged, its tailnet address, a hosts alias or a CIDR range, is refused.
THE_GRANT = {"src": ["group:franca-learners"], "dst": [FRANCA_TAG], "ip": HTTPS_ONLY}
THE_SECTIONS = {"groups", "tagOwners", "grants", "tests"}


def strip_hujson(text: str) -> str:
    """The text as plain JSON: comments outside strings are removed, and so are commas before a closing bracket."""
    out: list[str] = []
    i = 0
    in_string = False
    while i < len(text):
        char = text[i]
        if in_string:
            out.append(char)
            if char == "\\":
                out.append(text[i + 1])
                i += 1
            elif char == '"':
                in_string = False
        elif char == '"':
            in_string = True
            out.append(char)
        elif text.startswith("//", i):
            end = text.find("\n", i)
            i = len(text) if end == -1 else end
            continue
        elif text.startswith("/*", i):
            end = text.find("*/", i + 2)
            assert end != -1, "a block comment is not closed"
            i = end + 2
            continue
        else:
            out.append(char)
        i += 1
    return re.sub(r",(\s*[\]}])", r"\1", "".join(out))


def policy_from(markdown: str) -> dict[str, Any]:
    for block in re.findall(r"```json\n(.*?)```", markdown, re.DOTALL):
        if '"tagOwners"' in block:
            loaded: dict[str, Any] = json.loads(strip_hujson(block))
            return loaded
    raise AssertionError("no json block with tagOwners in the document")


@pytest.fixture(scope="module")
def policy() -> dict[str, Any]:
    return policy_from(DOC.read_text(encoding="utf-8"))


def addresses_in(policy: dict[str, Any]) -> list[str]:
    found = [address for members in policy.get("groups", {}).values() for address in members]
    found += [test["src"] for test in policy.get("tests", []) if "@" in test["src"]]
    return found


def test_hujson_comments_and_trailing_commas_are_removed() -> None:
    text = '{\n  // a comment\n  "a": "http://x", /* block */ "b": [1, 2,],\n}'
    assert json.loads(strip_hujson(text)) == {"a": "http://x", "b": [1, 2]}


def test_the_policy_has_one_grant_and_no_other_sections(policy: dict[str, Any]) -> None:
    assert policy["grants"] == [THE_GRANT]
    assert set(policy) == THE_SECTIONS


def test_there_is_no_tailscale_ssh(policy: dict[str, Any]) -> None:
    assert "ssh" not in policy


def test_the_policy_uses_grants_only(policy: dict[str, Any]) -> None:
    assert "acls" not in policy
    assert policy["grants"]


def test_franca_cannot_open_connections(policy: dict[str, Any]) -> None:
    for grant in policy["grants"]:
        assert FRANCA_TAG not in grant["src"], grant
        assert "autogroup:tagged" not in grant["src"], grant


def test_only_https_is_open_to_franca(policy: dict[str, Any]) -> None:
    to_franca = [grant for grant in policy["grants"] if FRANCA_TAG in grant["dst"]]
    assert to_franca
    for grant in to_franca:
        assert grant["ip"] == HTTPS_ONLY, grant
        assert "app" not in grant, grant
    for grant in policy["grants"]:
        assert "*" not in grant["dst"], grant


def test_franca_is_reached_by_a_named_group_only(policy: dict[str, Any]) -> None:
    for grant in policy["grants"]:
        if FRANCA_TAG in grant["dst"]:
            assert all(source.startswith("group:") for source in grant["src"]), grant


def test_a_persons_devices_cannot_reach_each_other(policy: dict[str, Any]) -> None:
    assert not [grant for grant in policy["grants"] if "autogroup:self" in grant["dst"]]


def test_funnel_exit_nodes_and_routes_cannot_be_approved_by_the_policy(policy: dict[str, Any]) -> None:
    funnel = [rule for rule in policy.get("nodeAttrs", []) if "funnel" in rule.get("attr", [])]
    assert not funnel
    assert "autoApprovers" not in policy


def test_the_tag_belongs_to_admins(policy: dict[str, Any]) -> None:
    assert policy["tagOwners"] == {FRANCA_TAG: ["autogroup:admin"]}


def test_the_policy_tests_check_https_and_the_other_ports(policy: dict[str, Any]) -> None:
    tests = policy["tests"]
    learners = [test for test in tests if test["src"].startswith("group:")]
    assert learners, "no test for the learners group"
    for test in learners:
        assert test.get("proto") == "tcp"
        assert test["accept"] == [f"{FRANCA_TAG}:443"]
        denied = {int(destination.rsplit(":", 1)[1]) for destination in test["deny"]}
        assert denied >= OTHER_PORTS
    outsiders = [test for test in tests if f"{FRANCA_TAG}:443" in test.get("deny", [])]
    assert outsiders, "no test that an address outside the group is refused"
    groups = policy["groups"]
    for test in outsiders:
        assert not test.get("accept")
        assert not any(test["src"] in members for members in groups.values()), test


def test_the_addresses_are_placeholders(policy: dict[str, Any]) -> None:
    addresses = addresses_in(policy)
    assert addresses
    for address in addresses:
        assert address.endswith(PLACEHOLDER_DOMAIN), f"{address} is not a placeholder address"


POLICY_CHECKS = [
    test_the_policy_has_one_grant_and_no_other_sections,
    test_there_is_no_tailscale_ssh,
    test_the_policy_uses_grants_only,
    test_franca_cannot_open_connections,
    test_only_https_is_open_to_franca,
    test_franca_is_reached_by_a_named_group_only,
    test_a_persons_devices_cannot_reach_each_other,
    test_funnel_exit_nodes_and_routes_cannot_be_approved_by_the_policy,
    test_the_tag_belongs_to_admins,
    test_the_policy_tests_check_https_and_the_other_ports,
    test_the_addresses_are_placeholders,
]

ALL_PORTS = ["*"]
LEARNERS = ["group:franca-learners"]


def with_grant(grant: dict[str, Any]) -> Any:
    def mutate(policy: dict[str, Any]) -> None:
        policy["grants"].append(grant)

    return mutate


def with_host_alias(policy: dict[str, Any]) -> None:
    policy["hosts"] = {"franca-pc": "100.101.102.103"}
    policy["grants"].append({"src": LEARNERS, "dst": ["franca-pc"], "ip": ALL_PORTS})


@pytest.mark.parametrize(
    "mutate",
    [
        with_grant({"src": LEARNERS, "dst": ["autogroup:tagged"], "ip": ALL_PORTS}),
        with_grant({"src": LEARNERS, "dst": ["100.101.102.103"], "ip": ALL_PORTS}),
        with_host_alias,
        with_grant({"src": LEARNERS, "dst": ["100.64.0.0/10"], "ip": ALL_PORTS}),
        with_grant({"src": ["autogroup:member"], "dst": ["autogroup:member"], "ip": ALL_PORTS}),
    ],
    ids=["autogroup-tagged", "tailnet-address", "hosts-alias", "cidr", "member-to-member"],
)
def test_a_policy_that_opens_more_is_refused(policy: dict[str, Any], mutate: Any) -> None:
    changed = json.loads(json.dumps(policy))
    mutate(changed)
    refused = []
    for check in POLICY_CHECKS:
        try:
            check(changed)
        except AssertionError:
            refused.append(check.__name__)
    assert refused, "no check refuses the changed policy"
