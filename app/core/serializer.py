from datetime import date, datetime
import re


from tortoise.models import Model

def serialize_data(data) -> any:
  if isinstance(data, list):
    return [serialize_data(item) for item in data]

  if isinstance(data, Model):
    serialized = {}
    for field_name, field_obj in data._meta.fields_map.items():
      # Check if field is relationship
      class_name = field_obj.__class__.__name__
      if class_name in ('ForeignKeyFieldInstance', 'OneToOneFieldInstance'):
        private_attr = f"_{field_name}"
        if hasattr(data, private_attr) and getattr(data, private_attr) is not None:
          # Relation is loaded
          val = getattr(data, private_attr)
          serialized[field_name] = serialize_data(val)
        else:
          # Relation not loaded, store FK ID
          id_attr = f"{field_name}_id"
          if hasattr(data, id_attr):
            serialized[id_attr] = getattr(data, id_attr)
      elif class_name in ('BackwardFKRelation', 'BackwardOneToOneRelation', 'ManyToManyFieldInstance'):
        # Skip backward relations by default
        continue
      else:
        # Standard field
        val = getattr(data, field_name)
        if isinstance(val, (datetime, date)):
          serialized[field_name] = str(val)
        elif hasattr(val, '__str__') and val.__class__.__name__ == 'Decimal':
          serialized[field_name] = float(val)
        else:
          serialized[field_name] = val
    return serialized

  if isinstance(data, dict):
    serialized = {}
    for key, value in data.items():
      if isinstance(value, (datetime, date)):
        serialized[key] = str(value)
      elif isinstance(value, Model):
        serialized[key] = serialize_data(value)
      elif isinstance(value, list):
        serialized[key] = [serialize_data(item) for item in value]
      elif hasattr(value, '__str__') and value.__class__.__name__ == 'Decimal':
        serialized[key] = float(value)
      else:
        serialized[key] = value
    return serialized

  if isinstance(data, (datetime, date)):
    return str(data)

  if hasattr(data, '__str__') and data.__class__.__name__ == 'Decimal':
    return float(data)

  return data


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


