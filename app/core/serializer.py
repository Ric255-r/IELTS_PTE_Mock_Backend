from datetime import date, datetime
import re


def serialize_data(data: dict) -> dict:
  serialized = {}
  for key, value in data.items():
    if isinstance(value, (datetime, date)):
      serialized[key] = str(value)
    else:
      serialized[key] = value
  return serialized


def escape_raw_latex_json(content: str | None) -> str | None:
  if content is None:
    return None

  content = _escape_latex_backslashes(content)

  # Pattern to match valid JSON escapes we want to preserve (\\, \n, \") in group 1,
  # or match any other backslash.
  pattern = r'(\\[n"\\])|\\'

  def replace(match):
    if match.group(1):
      return match.group(1)  # Keep valid escape
    return r'\\'  # Escape single backslash

  return re.sub(pattern, replace, content)


def _escape_latex_backslashes(content: str) -> str:
  latex_commands = (
    # Fractions & Roots
    "frac", "dfrac", "tfrac", "sqrt",
    # Sums, Integrals & Limits
    "sum", "int", "prod", "coprod", "lim", "limits",
    # Greek letters (specifically those starting with b, f, n, r, t, or common ones)
    "alpha", "beta", "gamma", "delta", "epsilon", "zeta", "eta", "theta", "iota", "kappa", "lambda", "mu", "nu", "xi", "pi", "rho", "sigma", "tau", "upsilon", "phi", "chi", "psi", "omega",
    "Gamma", "Delta", "Theta", "Lambda", "Xi", "Pi", "Sigma", "Phi", "Psi", "Omega",
    # Operators & Relations (specifically check starting with t, n, l, g, etc.)
    "times", "cdot", "div", "pm", "mp", "ast", "star", "circ", "bullet", "cap", "cup",
    "leq", "geq", "neq", "approx", "cong", "equiv", "sim", "simeq", "propto", "parallel", "perp", "mid",
    # Sets, Logic & Arrows (specifically check starting with n, t, r)
    "in", "notin", "ni", "subset", "supset", "subseteq", "supseteq", "emptyset", "infty", "forall", "exists", "nexists", "neg", "lor", "land",
    "to", "gets", "leftarrow", "rightarrow", "leftrightarrow", "Leftarrow", "Rightarrow", "Leftrightarrow", "nearrow", "searrow", "swarrow", "nwarrow",
    # Parentheses, Layout & Typography
    "left", "right", "begin", "end", "over", "choose", "atop",
    "bar", "vec", "hat", "tilde", "dot", "ddot", "overline", "underline",
    "text", "textbf", "textit", "texttt", "mathrm", "mathbf", "mathit", "mathtt",
    # Geometry & Trig
    "sin", "cos", "tan", "cot", "sec", "csc", "log", "ln", "exp", "deg", "angle", "triangle",
  )
  command_pattern = "|".join(re.escape(command) for command in latex_commands)

  content = re.sub(rf'(?<!\\)\\({command_pattern})\b', r'\\\\\1', content)
  content = re.sub(r'(?<!\\)\\([\[\]\(\)])', r'\\\\\1', content)

  return content


