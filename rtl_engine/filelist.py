"""Recursive .f/.F filelist parser and relocated filelist writer."""

from __future__ import annotations

import fnmatch
import hashlib
import os
import re
import shlex
from pathlib import Path
from typing import Dict, List, Optional, Sequence, Set, Tuple, Union

from .models import FilelistError, FilelistPlan

_ENV_RE = re.compile(r"\$\{([A-Za-z_][A-Za-z0-9_]*)\}|\$([A-Za-z_][A-Za-z0-9_]*)")
_BLOCK_COMMENT_RE = re.compile(r"/\*.*?\*/", re.DOTALL)


def _expand_env(text: str, env_map: Dict[str, str]) -> str:
    def _repl(match: re.Match) -> str:
        name = match.group(1) or match.group(2)
        if name in env_map:
            return env_map[name]
        return match.group(0)

    return _ENV_RE.sub(_repl, text)


def _strip_comments(content: str) -> str:
    no_block = _BLOCK_COMMENT_RE.sub(" ", content)
    lines: List[str] = []
    for raw in no_block.splitlines():
        line = raw
        # Strip // and # line comments outside quotes
        out: List[str] = []
        in_sq = False
        in_dq = False
        i = 0
        n = len(line)
        while i < n:
            ch = line[i]
            if ch == "'" and not in_dq:
                in_sq = not in_sq
                out.append(ch)
                i += 1
            elif ch == '"' and not in_sq:
                in_dq = not in_dq
                out.append(ch)
                i += 1
            elif not in_sq and not in_dq:
                if ch == "/" and i + 1 < n and line[i + 1] == "/":
                    break
                if ch == "#":
                    break
                out.append(ch)
                i += 1
            else:
                out.append(ch)
                i += 1
        cleaned = "".join(out).strip()
        if cleaned:
            lines.append(cleaned)
    return "\n".join(lines)


def _resolve_path(raw: str, base_dir: Path) -> Path:
    p = Path(raw)
    if p.is_absolute():
        return p.resolve()
    return (base_dir / p).resolve()


def _append_unique(items: List[str], seen: Set[str], val: str) -> None:
    if val not in seen:
        seen.add(val)
        items.append(val)


def _matches_exclude(path_str: str, patterns: Sequence[str]) -> bool:
    if not patterns:
        return False
    p = Path(path_str)
    name = p.name
    posix = p.as_posix()
    for pat in patterns:
        pat_s = str(pat or "").strip()
        if not pat_s:
            continue
        if fnmatch.fnmatch(name, pat_s) or fnmatch.fnmatch(posix, pat_s) or fnmatch.fnmatch(posix, f"*{pat_s}"):
            return True
    return False


def parse_filelist(
    filelist_path: Union[Path, str],
    project_root: Union[Path, str],
    env: Optional[Dict[str, str]] = None,
    *,
    ignore_missing: bool = False,
    exclude_patterns: Optional[Sequence[str]] = None,
    file_overrides: Optional[Dict[str, str]] = None,
    extra_defines: Optional[Sequence[str]] = None,
    undefines: Optional[Sequence[str]] = None,
    extra_libdirs: Optional[Sequence[str]] = None,
    extra_libfiles: Optional[Sequence[str]] = None,
) -> FilelistPlan:
    """Recursively expand an EDA .f/.F filelist into canonical absolute paths."""
    root = Path(project_root).resolve()
    if not root.is_dir():
        raise FilelistError(f"Project root directory does not exist: {root}")

    env_map = dict(os.environ)
    env_map.setdefault("PROJECT_ROOT", str(root))
    if env:
        for k, v in env.items():
            if k:
                env_map[str(k)] = _expand_env(str(v), env_map)

    fl_raw = _expand_env(str(filelist_path), env_map)
    fl_path = _resolve_path(fl_raw, root)
    if not fl_path.is_file():
        raise FilelistError(f"Filelist does not exist: {fl_path}")

    excl_pats = [str(p).strip() for p in (exclude_patterns or ()) if str(p).strip()]
    undef_set = {str(u).strip() for u in (undefines or ()) if str(u).strip()}

    # Build override lookup keyed by canonical path, relative path, and basename
    override_by_abs: Dict[str, Path] = {}
    override_by_name: Dict[str, Path] = {}
    for orig_k, repl_v in (file_overrides or {}).items():
        ok = str(orig_k or "").strip()
        rv = _expand_env(str(repl_v or "").strip(), env_map)
        if not ok or not rv:
            continue
        repl_path = _resolve_path(rv, root)
        if not repl_path.is_file():
            if ignore_missing:
                continue
            raise FilelistError(f"Override target file does not exist: {repl_path} (for '{ok}')")
        if "/" in ok or "\\" in ok:
            override_by_abs[str(_resolve_path(_expand_env(ok, env_map), root))] = repl_path
        else:
            override_by_name[ok] = repl_path

    incdirs: List[str] = []
    incdir_seen: Set[str] = set()
    defines: List[Tuple[str, Optional[str]]] = []
    define_seen: Set[Tuple[str, Optional[str]]] = set()
    libdirs: List[str] = []
    libdir_seen: Set[str] = set()
    libfiles: List[str] = []
    libfile_seen: Set[str] = set()
    libext: List[str] = []
    libext_seen: Set[str] = set()
    source_files: List[str] = []
    source_seen: Set[str] = set()
    passthrough: List[str] = []
    param_overrides: List[Tuple[str, str]] = []
    param_override_seen: Set[Tuple[str, str]] = set()
    missing_files: List[str] = []
    missing_seen: Set[str] = set()
    excluded_files: List[str] = []
    excluded_seen: Set[str] = set()
    overridden_files: List[Dict[str, str]] = []
    overridden_seen: Set[Tuple[str, str]] = set()

    def _add_define(spec: str) -> None:
        s = spec.strip()
        if not s or s == "define":
            return
        if "=" in s:
            name, val = s.split("=", 1)
            pair: Tuple[str, Optional[str]] = (name.strip(), val.strip())
        else:
            pair = (s, None)
        if not pair[0] or pair[0] in undef_set:
            return
        if pair not in define_seen:
            define_seen.add(pair)
            defines.append(pair)

    def _apply_override(p: Path) -> Path:
        key = str(p)
        repl = override_by_abs.get(key) or override_by_name.get(p.name)
        if repl is not None and str(repl) != key:
            pair = (key, str(repl))
            if pair not in overridden_seen:
                overridden_seen.add(pair)
                overridden_files.append({"from": key, "to": str(repl)})
            return repl
        return p

    def _visit(current_fl: Path, rel_base: Path, active_stack: List[Path]) -> None:
        if current_fl in active_stack:
            chain = " -> ".join(str(p) for p in active_stack + [current_fl])
            raise FilelistError(f"Circular filelist include detected: {chain}")
        if not current_fl.is_file():
            if ignore_missing:
                _append_unique(missing_files, missing_seen, str(current_fl))
                return
            raise FilelistError(f"Included filelist does not exist: {current_fl}")

        try:
            text = current_fl.read_text(encoding="utf-8", errors="replace")
        except OSError as exc:
            raise FilelistError(f"Failed to read filelist {current_fl}: {exc}") from exc

        cleaned = _strip_comments(text)
        tokens: List[str] = []
        for line in cleaned.splitlines():
            try:
                line_tokens = shlex.split(line)
            except ValueError as exc:
                raise FilelistError(f"Syntax error in filelist {current_fl}: {exc}") from exc
            tokens.extend(_expand_env(tok, env_map) for tok in line_tokens)

        next_stack = active_stack + [current_fl]
        idx = 0
        while idx < len(tokens):
            tok = tokens[idx]
            idx += 1

            if tok in ("-f", "-F"):
                if idx >= len(tokens):
                    raise FilelistError(f"Missing path argument after {tok} in {current_fl}")
                nested_raw = tokens[idx]
                idx += 1
                nested_path = _resolve_path(nested_raw, rel_base)
                nested_base = nested_path.parent if tok == "-F" else root
                _visit(nested_path, nested_base, next_stack)
                continue

            if tok.startswith("+incdir+"):
                rest = tok[len("+incdir+"):]
                for part in rest.split("+"):
                    part = part.strip()
                    if not part:
                        continue
                    resolved_p = _resolve_path(part, rel_base)
                    if ignore_missing and not resolved_p.is_dir():
                        _append_unique(missing_files, missing_seen, str(resolved_p))
                        continue
                    _append_unique(incdirs, incdir_seen, str(resolved_p))
                continue

            if tok.startswith("+define+"):
                rest = tok[len("+define+"):]
                for part in rest.split("+"):
                    _add_define(part)
                continue

            if tok.startswith("+libext+"):
                rest = tok[len("+libext+"):]
                for part in rest.split("+"):
                    part = part.strip()
                    if not part:
                        continue
                    _append_unique(libext, libext_seen, part)
                continue

            if tok == "-y":
                if idx >= len(tokens):
                    raise FilelistError(f"Missing directory after -y in {current_fl}")
                resolved_p = _resolve_path(tokens[idx], rel_base)
                idx += 1
                if ignore_missing and not resolved_p.is_dir():
                    _append_unique(missing_files, missing_seen, str(resolved_p))
                    continue
                _append_unique(libdirs, libdir_seen, str(resolved_p))
                continue

            if tok == "-v":
                if idx >= len(tokens):
                    raise FilelistError(f"Missing file after -v in {current_fl}")
                resolved_p = _apply_override(_resolve_path(tokens[idx], rel_base))
                idx += 1
                if _matches_exclude(str(resolved_p), excl_pats):
                    _append_unique(excluded_files, excluded_seen, str(resolved_p))
                    continue
                if ignore_missing and not resolved_p.is_file():
                    _append_unique(missing_files, missing_seen, str(resolved_p))
                    continue
                _append_unique(libfiles, libfile_seen, str(resolved_p))
                continue

            if tok.startswith("-I") and len(tok) > 2:
                resolved_p = _resolve_path(tok[2:], rel_base)
                if ignore_missing and not resolved_p.is_dir():
                    _append_unique(missing_files, missing_seen, str(resolved_p))
                    continue
                _append_unique(incdirs, incdir_seen, str(resolved_p))
                continue

            if tok == "-I":
                if idx >= len(tokens):
                    raise FilelistError(f"Missing directory after -I in {current_fl}")
                resolved_p = _resolve_path(tokens[idx], rel_base)
                idx += 1
                if ignore_missing and not resolved_p.is_dir():
                    _append_unique(missing_files, missing_seen, str(resolved_p))
                    continue
                _append_unique(incdirs, incdir_seen, str(resolved_p))
                continue

            if tok == "-D":
                if idx >= len(tokens):
                    raise FilelistError(f"Missing macro name after -D in {current_fl}")
                spec = tokens[idx]
                idx += 1
                _add_define(spec)
                continue

            if tok.startswith("-D") and len(tok) > 2:
                _add_define(tok[2:])
                continue

            # R06: extract top-level parameter overrides (-Gname=val / -G name=val / -Ptop.name=val)
            if tok == "-G" and idx < len(tokens) and "=" in tokens[idx]:
                spec = tokens[idx]
                idx += 1
                pname, pval = spec.split("=", 1)
                pair = (pname.strip(), pval.strip())
                if pair[0] and pair not in param_override_seen:
                    param_override_seen.add(pair)
                    param_overrides.append(pair)
                passthrough.append(f"-G{spec}")
                continue

            if tok.startswith("-G") and len(tok) > 2 and "=" in tok[2:]:
                spec = tok[2:]
                pname, pval = spec.split("=", 1)
                pair = (pname.strip(), pval.strip())
                if pair[0] and pair not in param_override_seen:
                    param_override_seen.add(pair)
                    param_overrides.append(pair)
                passthrough.append(tok)
                continue

            if tok.startswith("-P") and len(tok) > 2 and "=" in tok[2:]:
                spec = tok[2:]
                lhs, pval = spec.split("=", 1)
                pname = lhs.rsplit(".", 1)[-1].strip()
                pair = (pname, pval.strip())
                if pair[0] and pair not in param_override_seen:
                    param_override_seen.add(pair)
                    param_overrides.append(pair)
                passthrough.append(tok)
                continue

            if tok.startswith("+") or tok.startswith("-"):
                passthrough.append(tok)
                continue

            resolved_src = _apply_override(_resolve_path(tok, rel_base))
            if _matches_exclude(str(resolved_src), excl_pats):
                _append_unique(excluded_files, excluded_seen, str(resolved_src))
                continue
            if not resolved_src.is_file():
                if ignore_missing:
                    _append_unique(missing_files, missing_seen, str(resolved_src))
                    continue
                raise FilelistError(
                    f"Source file listed in {current_fl} does not exist: {resolved_src} (from '{tok}')"
                )
            _append_unique(source_files, source_seen, str(resolved_src))

    initial_base = fl_path.parent if fl_path.suffix == ".F" else root
    _visit(fl_path, initial_base, [])

    # Apply project-level extra defines & FPGA/RTL library directories/files
    for d in extra_defines or ():
        _add_define(str(d))
    for ld in extra_libdirs or ():
        ld_s = _expand_env(str(ld or "").strip(), env_map)
        if not ld_s:
            continue
        ld_p = _resolve_path(ld_s, root)
        if ld_p.is_dir():
            _append_unique(libdirs, libdir_seen, str(ld_p))
        elif ignore_missing:
            _append_unique(missing_files, missing_seen, str(ld_p))
        else:
            raise FilelistError(f"Extra library directory does not exist: {ld_p}")
    for lf in extra_libfiles or ():
        lf_s = _expand_env(str(lf or "").strip(), env_map)
        if not lf_s:
            continue
        lf_p = _resolve_path(lf_s, root)
        if lf_p.is_file():
            _append_unique(libfiles, libfile_seen, str(lf_p))
        elif ignore_missing:
            _append_unique(missing_files, missing_seen, str(lf_p))
        else:
            raise FilelistError(f"Extra library file does not exist: {lf_p}")

    return FilelistPlan(
        project_root=str(root),
        filelist_path=str(fl_path),
        incdirs=incdirs,
        defines=defines,
        libdirs=libdirs,
        libfiles=libfiles,
        libext=libext,
        source_files=source_files,
        passthrough_flags=passthrough,
        param_overrides=param_overrides,
        missing_files=missing_files,
        excluded_files=excluded_files,
        overridden_files=overridden_files,
    )


def _quote_fl_token(tok: str) -> str:
    """Quote a filelist path or option token if it contains whitespace or quotes (R08)."""
    if any(ch in tok for ch in (" ", "\t", '"')):
        escaped = tok.replace("\\", "\\\\").replace('"', '\\"')
        return f'"{escaped}"'
    return tok


def compute_filelist_fingerprint(plan: FilelistPlan) -> str:
    """Compute a fast SHA-256 fingerprint over filelist bytes and source/lib file stats (R10)."""
    h = hashlib.sha256()
    fl = Path(plan.filelist_path)
    h.update(f"fl:{plan.filelist_path}\n".encode("utf-8"))
    try:
        h.update(fl.read_bytes())
    except OSError:
        h.update(b"<missing-filelist>")
    for inc in plan.incdirs:
        h.update(f"I:{inc}\n".encode("utf-8"))
    for k, v in plan.defines:
        h.update(f"D:{k}={v}\n".encode("utf-8"))
    for k, v in plan.param_overrides:
        h.update(f"G:{k}={v}\n".encode("utf-8"))
    for src in list(plan.source_files) + list(plan.libfiles):
        try:
            st = os.stat(src)
            h.update(f"F:{src}:{st.st_size}:{st.st_mtime_ns}\n".encode("utf-8"))
        except OSError:
            h.update(f"F:{src}:missing\n".encode("utf-8"))
    return h.hexdigest()


def write_relocated_filelist(
    out_path: Path,
    plan: FilelistPlan,
    extra_before_top: Optional[Sequence[Union[Path, str]]] = None,
    file_replacements: Optional[Dict[str, str]] = None,
    top_source_file: Optional[str] = None,
    insert_extras_after_top: bool = False,
    drop_sources: Optional[Sequence[Union[Path, str]]] = None,
    extra_incdirs: Optional[Sequence[Union[Path, str]]] = None,
) -> Path:
    """Write a self-contained relocated .f filelist using absolute paths."""
    out = Path(out_path).resolve()
    out.parent.mkdir(parents=True, exist_ok=True)
    replacements = {
        str(Path(k).resolve()): str(Path(v).resolve())
        for k, v in (file_replacements or {}).items()
    }
    dropped = {str(Path(p).resolve()) for p in (drop_sources or ())}
    extras = [str(Path(p).resolve()) for p in (extra_before_top or [])]
    top_key = str(Path(top_source_file).resolve()) if top_source_file else None

    lines: List[str] = []
    emitted_incdirs: Set[str] = set()
    for inc in list(plan.incdirs) + [str(Path(d).resolve()) for d in (extra_incdirs or ())]:
        if inc and inc not in emitted_incdirs:
            emitted_incdirs.add(inc)
            lines.append(_quote_fl_token(f"+incdir+{inc}"))
    for name, val in plan.defines:
        def_tok = f"+define+{name}={val}" if val is not None else f"+define+{name}"
        lines.append(_quote_fl_token(def_tok))
    if plan.libext:
        lines.append("+libext+" + "+".join(plan.libext))
    for ld in plan.libdirs:
        lines.append(f"-y {_quote_fl_token(ld)}")

    used_replacements: Set[str] = set()
    for lf in plan.libfiles:
        canon_lf = str(Path(lf).resolve())
        if canon_lf in dropped and canon_lf not in replacements:
            continue
        if canon_lf in replacements:
            if top_key and canon_lf == top_key:
                continue
            used_replacements.add(canon_lf)
            lines.append(f"-v {_quote_fl_token(replacements[canon_lf])}")
            continue
        lines.append(f"-v {_quote_fl_token(canon_lf)}")
    for flag in plan.passthrough_flags:
        lines.append(_quote_fl_token(flag))

    emitted_sources: List[str] = []
    seen: Set[str] = set()
    insert_idx: Optional[int] = None

    for orig_src in plan.source_files:
        canon = str(Path(orig_src).resolve())
        if canon in dropped and canon not in replacements:
            continue
        if canon in replacements:
            used_replacements.add(canon)
        mapped = replacements.get(canon, canon)
        if top_key and canon == top_key and insert_idx is None:
            insert_idx = len(emitted_sources) + (1 if insert_extras_after_top else 0)
        if mapped not in seen:
            seen.add(mapped)
            emitted_sources.append(mapped)

    # Ensure replaced files (e.g., top loaded from -v/-y) are still emitted
    for orig_k, repl_v in replacements.items():
        if orig_k not in used_replacements and repl_v not in seen:
            if top_key and orig_k == top_key and insert_idx is None:
                insert_idx = len(emitted_sources) + (1 if insert_extras_after_top else 0)
            seen.add(repl_v)
            emitted_sources.append(repl_v)

    if extras:
        if insert_idx is None:
            insert_idx = len(emitted_sources) if insert_extras_after_top else (max(0, len(emitted_sources) - 1) if emitted_sources else 0)
        unique_extras = [e for e in extras if e not in seen]
        emitted_sources[insert_idx:insert_idx] = unique_extras

    lines.extend(_quote_fl_token(p) for p in emitted_sources)
    out.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return out
