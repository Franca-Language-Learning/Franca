"""Checking of typed and spoken answers, with feedback on errors.

Other modules import this module's package root only (franca.checking), never its submodules.

The answer checker for typed answers (story E07-001) is check_answer in answers.py, with the verdicts and the rules
for varieties, accent slips and typos in its docstring. The normalisation of answers is in normalising.py and the
distance between words in distance.py. The pack builder (franca.catalogue) runs each pack's answer tests with
check_answer.

The error classes of a wrong or almost answer (story E07-002) are named by find_errors in error_classes.py, from the
words that a parser gives (parsing.py) and the checker rules of the pack (pack_rules.py, which defines the match of a
rule). The rows of checking_feedback are written and read in feedback_rows.py.
"""

from franca.checking.answers import DEFAULT_TOLERANCE, Accepted, AnswerChecker, Tolerance, Verdict, VerdictName, check_answer
from franca.checking.error_classes import Finding, GapContext, find_errors, text_around
from franca.checking.feedback_rows import other_variety_note, save_feedback, saved_feedback
from franca.checking.normalising import normalise
from franca.checking.pack_rules import CheckerRule, CheckerRuleError, RulesFor, WordPattern, checker_rules, no_pack_rules
from franca.checking.parsing import Parser, ParserFor, SpacyParser, Token, parser_for, split_words

__all__ = [
    "DEFAULT_TOLERANCE",
    "Accepted",
    "AnswerChecker",
    "CheckerRule",
    "CheckerRuleError",
    "Finding",
    "GapContext",
    "Parser",
    "ParserFor",
    "RulesFor",
    "SpacyParser",
    "Token",
    "Tolerance",
    "Verdict",
    "VerdictName",
    "WordPattern",
    "check_answer",
    "checker_rules",
    "find_errors",
    "no_pack_rules",
    "normalise",
    "other_variety_note",
    "parser_for",
    "save_feedback",
    "saved_feedback",
    "split_words",
    "text_around",
]
