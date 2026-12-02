"""Checking of typed and spoken answers, with feedback on errors.

Other modules import this module's package root only (franca.checking), never its submodules.

The answer checker for typed answers (story E07-001) is check_answer in answers.py, with the verdicts and the rules
for varieties, accent slips and typos in its docstring. The normalisation of answers is in normalising.py and the
distance between words in distance.py. The pack builder (franca.catalogue) runs each pack's answer tests with
check_answer.
"""

from franca.checking.answers import DEFAULT_TOLERANCE, Accepted, AnswerChecker, Tolerance, Verdict, VerdictName, check_answer
from franca.checking.normalising import normalise

__all__ = [
    "DEFAULT_TOLERANCE",
    "Accepted",
    "AnswerChecker",
    "Tolerance",
    "Verdict",
    "VerdictName",
    "check_answer",
    "normalise",
]
