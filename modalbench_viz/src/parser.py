"""
Metadata extraction from benchmark CSV filenames and formula paths.

Filename example:
  K45.Unsat4.45_trans_euc1_euc2.Def-2023-04-12_mlple.CEGARBox.AMD.csv

Row path example:
  samples4/k45_branch_p/k45_branch_p.0001.45_trans_euc1_euc2.Def-2023-04-12_mlple
  unsat/k_branch_p/k_branch_p.0001
  sat/k_poly_n/k_poly_n.0001

Author: Iqbal Hussain Syed
Copyright (c) 2026 Iqbal Hussain Syed
MSc Computer Science (COMP702), University of Liverpool
"""

from __future__ import annotations

import re
from dataclasses import dataclass, asdict
from pathlib import Path
from typing import Any, Optional


# Known provers appear as the last significant token before .AMD.csv
PROVER_PATTERNS = [
    (re.compile(r"\.CEGARBox(?:\.|$)", re.I), "CEGARBox"),
    (re.compile(r"\.Spartacus(?:-[\d.]+)?(?:\.|$)", re.I), "Spartacus"),
    # Composite KSP pipeline names (two KSP segments)
    (
        re.compile(
            r"\.(KSP-simp_mlple\+Ax\.KSP-2023-04-12_cord_mlple_K)(?:\.|$)",
            re.I,
        ),
        "KSP-simp_mlple+Ax.KSP-2023-04-12_cord_mlple_K",
    ),
    (
        re.compile(r"\.(KSP-2023-04-12_cord_ple_ires_K)(?:\.|$)", re.I),
        "KSP-2023-04-12_cord_ple_ires_K",
    ),
    (
        re.compile(r"\.(KSP-2023-04-12_cord_mlple_K)(?:\.|$)", re.I),
        "KSP-2023-04-12_cord_mlple_K",
    ),
    (
        re.compile(r"\.(KSP-2023-04-12-simp_mlple\+Ax)(?:\.|$)", re.I),
        "KSP-2023-04-12-simp_mlple+Ax",
    ),
    (re.compile(r"\.(KSP[^.]+)(?:\.|$)", re.I), None),  # generic KSP fallback
]

REDUCTION_TOKENS = [
    "KSP-2023-04-12-simp_mlple+Ax",
    "KSP-simp_mlple+Ax",
    "Def-2023-04-12_mlple",
]


def _detect_reduction(stem: str) -> str:
    """Return the reduction token found in the filename, or 'none'."""
    for token in REDUCTION_TOKENS:
        if token.lower() in stem.lower():
            return token
    return "none"

# Logics that may appear as filename prefixes (longest first)
LOGIC_PREFIXES = [
    "KD45",
    "K45",
    "K4B",
    "K4D",
    "K5D",
    "KDB",
    "KTB",
    "KBT",  # alternate ordering seen in some family paths
    "KT4",
    "S4",
    "S5",
    "KB",
    "KD",
    "KT",
    "K4",
    "K5",
    "K",
]

FAMILY_RE = re.compile(
    r"(?P<family>"
    r"k\d*[a-z]*_(?:branch|path|ph|poly|t4p|md|s5)_[pn]"
    r"|s4_(?:branch|path|ph|poly|t4p|md|s5)_[pn]"
    r"|s5_(?:branch|path|ph|poly|t4p|md)_[pn]"
    r"|[a-z0-9]+_(?:branch|path|ph|poly|t4p|md|s5)_[pn]"
    r")",
    re.I,
)

FORMULA_ID_RE = re.compile(
    r"(?P<family>[a-z0-9_]+)[./](?P<id>\d{3,5})",
    re.I,
)

# Core family suffix used for UI filters (branch_p, poly_n, …)
FAMILY_CORE_RE = re.compile(
    r"(?P<short>(?:branch|path|ph|poly|t4p|md|s5)_[pn])$",
    re.I,
)


@dataclass
class FileMetadata:
    """Metadata extracted from a benchmark CSV filename."""

    filename: str
    logic: str
    sat_status: str  # Sat | Unsat | Unknown
    axiom_config: str
    reduction: str
    prover: str
    configuration: str
    machine: str
    raw_stem: str

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass
class FormulaMetadata:
    """Metadata extracted from a formula path inside a CSV row."""

    formula_path: str
    family: str
    family_short: str
    formula_id: str
    formula_key: str  # stable key: family_short + id
    sat_hint: Optional[str] = None  # sat/unsat from path prefix if present

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


def _detect_prover(stem: str) -> tuple[str, str]:
    """Return (prover_name, full_configuration_token)."""
    for pattern, fixed_name in PROVER_PATTERNS:
        m = pattern.search(stem)
        if m:
            token = m.group(1) if m.lastindex else m.group(0).strip(".")
            if fixed_name is None:
                # Generic KSP
                name = "KSP"
                config = token
            elif fixed_name.startswith("KSP"):
                name = "KSP"
                config = fixed_name
            elif fixed_name == "CEGARBox":
                name = "CEGARBox"
                config = "default"
            elif fixed_name == "Spartacus":
                name = "Spartacus"
                # Keep version if present (e.g. Spartacus-1.1.3)
                config = token if token and token.lower() != "spartacus" else "1.1.3"
            else:
                name = fixed_name
                config = token if token else fixed_name
            return name, config
    return "Unknown", "default"


def _detect_logic(stem: str) -> tuple[str, str]:
    """
    Return (logic, remainder_after_logic_prefix).

    Handles:
      K45.Unsat4....
      Sat.45_trans_euc1_euc2....
      K.Unsat4.K_none....
    """
    if stem.startswith("Sat.") or stem.startswith("Sat_"):
        # Satisfiable suite: logic is inferred later from axiom config / path
        return "MULTI", stem[4:]  # drop "Sat."

    for logic in LOGIC_PREFIXES:
        if stem.startswith(logic + ".") or stem.startswith(logic + "_"):
            rest = stem[len(logic) + 1 :]
            return logic, rest
    return "Unknown", stem


def _detect_sat_status(stem: str, rest: str) -> str:
    if stem.startswith("Sat.") or stem.lower().startswith("sat."):
        return "Sat"
    if re.search(r"Unsat", stem, re.I):
        return "Unsat"
    if rest.lower().startswith("sat"):
        return "Sat"
    return "Unknown"


def _parse_axiom_and_reduction(rest: str, prover_config: str) -> tuple[str, str]:
    """
    From the middle of the stem, extract axiom configuration and reduction tag.

    Examples of rest after logic:
      Unsat4.45_trans_euc1_euc2.Def-2023-04-12_mlple.CEGARBox.AMD
      45_trans_euc1_euc2.Def-2023-04-12_mlple.CEGARBox.AMD
      Unsat4.K_none.Def-2023-04-12_mlple.Spartacus-1.1.3.AMD
    """
    # Drop machine and prover tokens from the end for cleaner middle parse
    cleaned = rest
    cleaned = re.sub(r"\.AMD$", "", cleaned, flags=re.I)
    for _, name in PROVER_PATTERNS:
        if name:
            cleaned = re.sub(re.escape("." + name) + r"$", "", cleaned, flags=re.I)
    cleaned = re.sub(r"\.Spartacus(?:-[\d.]+)?$", "", cleaned, flags=re.I)
    cleaned = re.sub(r"\.CEGARBox$", "", cleaned, flags=re.I)
    cleaned = re.sub(r"\.KSP[^.]*$", "", cleaned, flags=re.I)
    # May leave composite KSP still; strip known configs
    for cfg in (
        "KSP-simp_mlple+Ax.KSP-2023-04-12_cord_mlple_K",
        "KSP-2023-04-12_cord_ple_ires_K",
        "KSP-2023-04-12_cord_mlple_K",
        "KSP-2023-04-12-simp_mlple+Ax",
    ):
        cleaned = cleaned.replace("." + cfg, "")

    parts = [p for p in cleaned.split(".") if p]

    # Remove UnsatN / Sat prefixes from parts
    parts = [p for p in parts if not re.match(r"^(Unsat\d*|Sat)$", p, re.I)]

    reduction = ""
    axiom = ""
    for p in parts:
        if re.match(r"^Def-", p, re.I) or p.startswith("Def"):
            reduction = p
        elif not axiom:
            axiom = p
        else:
            # Extra tokens fold into axiom/config description
            axiom = f"{axiom}.{p}" if axiom else p

    if not axiom:
        axiom = "none"
    if not reduction:
        reduction = "none"
    return axiom, reduction


def infer_logic_from_axiom(axiom_config: str, fallback: str = "K") -> str:
    """Map axiom configuration tokens to a modal logic label when prefix is MULTI/Sat."""
    a = axiom_config.lower()
    # Order matters: more specific combinations first
    mapping = [
        ("s5", "S5"),
        ("s4", "S4"),
        ("45d", "KD45"),
        ("45", "K45"),
        ("4b", "K4B"),
        ("4d", "K4D"),
        ("5d", "K5D"),
        ("db", "KDB"),
        ("tb", "KTB"),
        ("4_trans_ref", "S4"),
        ("euc1_euc2_ref", "S5"),
        ("trans_ref", "S4"),
        ("ref_sym", "KTB"),
        ("ser_sym", "KDB"),
        ("trans_sym", "K4B"),
        ("trans_ser", "K4D"),
        ("euc1_euc2_ser", "K5D"),
        ("euc1_euc2", "K5"),
        ("_trans", "K4"),
        ("trans", "K4"),
        ("_sym", "KB"),
        ("_ser", "KD"),
        ("_ref", "KT"),
        ("b_sym", "KB"),
        ("d_ser", "KD"),
        ("t_ref", "KT"),
        ("k_none", "K"),
        ("none", "K"),
    ]
    for key, logic in mapping:
        if key in a:
            return logic
    return fallback


def parse_filename(path: str | Path) -> FileMetadata:
    """Parse a benchmark CSV filename into structured metadata."""
    p = Path(path)
    filename = p.name
    stem = p.stem  # drops .csv
    # Often stem ends with .AMD
    raw_stem = stem

    prover, configuration = _detect_prover(stem)
    logic, rest = _detect_logic(stem)
    sat_status = _detect_sat_status(stem, rest)
    axiom_config, _ = _parse_axiom_and_reduction(rest, configuration)
    reduction = _detect_reduction(stem)

    if logic == "MULTI":
        logic = infer_logic_from_axiom(axiom_config)

    machine = "AMD" if re.search(r"\.AMD", stem, re.I) else "Unknown"

    return FileMetadata(
        filename=filename,
        logic=logic,
        sat_status=sat_status,
        axiom_config=axiom_config,
        reduction=reduction,
        prover=prover,
        configuration=configuration,
        machine=machine,
        raw_stem=raw_stem,
    )


def _short_family(family: str) -> str:
    """k45_branch_p -> branch_p ; k_poly_n -> poly_n ; kd45_path_p -> path_p"""
    m = FAMILY_CORE_RE.search(family)
    if m:
        return m.group("short").lower()
    parts = family.split("_")
    if len(parts) >= 2:
        return "_".join(parts[-2:]).lower()
    return family.lower()


def parse_formula_path(formula_path: str) -> FormulaMetadata:
    """
    Parse the first column of a benchmark CSV row.

    Accepts:
      samples4/k45_branch_p/k45_branch_p.0001....
      unsat/k_branch_p/k_branch_p.0001
      sat/k_poly_n/k_poly_n.0001
    """
    formula_path = formula_path.strip()
    sat_hint = None
    lower = formula_path.lower()
    if lower.startswith("sat/") or "/sat/" in lower:
        sat_hint = "Sat"
    if lower.startswith("unsat/") or "/unsat/" in lower:
        sat_hint = "Unsat"

    family = "unknown"
    formula_id = "0000"

    # Prefer directory segment that looks like a family folder
    segments = formula_path.replace("\\", "/").split("/")
    for seg in segments:
        fm = re.match(
            r"^(?P<fam>[a-z0-9]+_(?:branch|path|ph|poly|t4p|md|s5)_[pn])$",
            seg,
            re.I,
        )
        if fm:
            family = fm.group("fam")
            break

    # Formula id from basename: family.NNNN or family_NNNN
    basename = segments[-1] if segments else formula_path
    id_match = re.search(
        r"(?P<fam>[a-z0-9]+_(?:branch|path|ph|poly|t4p|md|s5)_[pn])[._](?P<id>\d+)",
        basename,
        re.I,
    )
    if id_match:
        family = id_match.group("fam")
        formula_id = id_match.group("id").zfill(4)
    else:
        # Generic: last number in basename
        num = re.search(r"(\d{3,5})", basename)
        if num:
            formula_id = num.group(1).zfill(4)
        fam2 = FAMILY_RE.search(formula_path)
        if fam2:
            family = fam2.group("family")

    family_short = _short_family(family)
    # Stable unique key: full family folder + id (short names collide across logics)
    formula_key = f"{family.lower()}_{formula_id}"

    return FormulaMetadata(
        formula_path=formula_path,
        family=family,
        family_short=family_short,
        formula_id=formula_id,
        formula_key=formula_key,
        sat_hint=sat_hint,
    )


def parse_time_value(raw: str) -> tuple[Optional[float], bool]:
    """
    Parse the second CSV column.
    Returns (time_seconds or None, is_timeout).
    """
    if raw is None:
        return None, True
    text = str(raw).strip()
    if not text or text.upper() == "TIMEOUT":
        return None, True
    try:
        return float(text), False
    except ValueError:
        return None, True
