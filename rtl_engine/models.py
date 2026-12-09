"""Data models and exceptions for the generic RTL Keep/Dummy engine."""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
from typing import Any, Dict, List, Optional, Tuple


class RTLEngineError(Exception):
    """Base error for RTL engine failures."""


class FilelistError(RTLEngineError):
    """Raised when parsing or resolving an RTL filelist fails."""


class AnalysisError(RTLEngineError):
    """Raised when pyslang parsing or elaboration fails."""

    def __init__(
        self,
        message: str,
        diagnostics: Optional[List[Dict[str, Any]]] = None,
        candidates: Optional[List[str]] = None,
    ):
        super().__init__(message)
        self.diagnostics = diagnostics or []
        self.candidates = candidates or []


class ValidationError(RTLEngineError):
    """Raised when a Keep/Dummy TransformConfig fails validation."""

    def __init__(self, message: str, validation: Optional["ValidationResult"] = None):
        super().__init__(message)
        self.validation = validation


@dataclass
class FilelistPlan:
    project_root: str
    filelist_path: str
    incdirs: List[str] = field(default_factory=list)
    defines: List[Tuple[str, Optional[str]]] = field(default_factory=list)
    libdirs: List[str] = field(default_factory=list)
    libfiles: List[str] = field(default_factory=list)
    libext: List[str] = field(default_factory=list)
    source_files: List[str] = field(default_factory=list)
    passthrough_flags: List[str] = field(default_factory=list)
    param_overrides: List[Tuple[str, str]] = field(default_factory=list)
    missing_files: List[str] = field(default_factory=list)
    excluded_files: List[str] = field(default_factory=list)
    overridden_files: List[Dict[str, str]] = field(default_factory=list)

    def to_dict(self) -> Dict[str, Any]:
        return {
            "project_root": self.project_root,
            "filelist_path": self.filelist_path,
            "incdirs": list(self.incdirs),
            "defines": [[k, v] for k, v in self.defines],
            "libdirs": list(self.libdirs),
            "libfiles": list(self.libfiles),
            "libext": list(self.libext),
            "source_files": list(self.source_files),
            "passthrough_flags": list(self.passthrough_flags),
            "param_overrides": [[k, v] for k, v in self.param_overrides],
            "missing_files": list(self.missing_files),
            "excluded_files": list(self.excluded_files),
            "overridden_files": list(self.overridden_files),
        }


@dataclass
class PortInfo:
    name: str
    direction: str  # "In", "Out", "InOut", "Ref", "Interface"
    type_str: str
    width_bits: int = 1
    is_interface: bool = False
    is_ref: bool = False
    range_left: Optional[int] = None
    range_right: Optional[int] = None

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)


@dataclass
class ParamInfo:
    name: str
    value: str
    type_str: str = ""
    is_type_param: bool = False

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)


@dataclass
class GenFrame:
    block_name: str
    genvar_name: str
    index_value: int

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)


@dataclass
class InstSyntaxRef:
    file_path: str
    stmt_start: int
    stmt_end: int
    type_start: int
    type_end: int
    hier_start: int
    hier_end: int
    hier_index: int
    hier_count: int
    param_start: Optional[int] = None
    param_end: Optional[int] = None
    params_are_positional: bool = False
    in_macro_expansion: bool = False

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)


@dataclass
class InstanceNode:
    path: str
    instance_name: str
    module_name: str
    parent_path: Optional[str]
    depth: int
    is_leaf: bool
    def_file: str
    def_line: int
    inst_file: Optional[str] = None
    inst_line: Optional[int] = None
    parameters: List[ParamInfo] = field(default_factory=list)
    ports: List[PortInfo] = field(default_factory=list)
    gen_frames: List[GenFrame] = field(default_factory=list)
    inst_ref: Optional[InstSyntaxRef] = None
    unsupported_reasons: List[str] = field(default_factory=list)
    is_blackbox: bool = False
    has_truncated_children: bool = False
    canonical_id: str = ""
    is_escaped_name: bool = False
    children: List["InstanceNode"] = field(default_factory=list)

    def to_dict(self) -> Dict[str, Any]:
        return {
            "path": self.path,
            "instance_name": self.instance_name,
            "module_name": self.module_name,
            "parent_path": self.parent_path,
            "depth": self.depth,
            "is_leaf": self.is_leaf,
            "is_blackbox": self.is_blackbox,
            "has_truncated_children": self.has_truncated_children,
            "canonical_id": self.canonical_id or self.path,
            "is_escaped_name": self.is_escaped_name,
            "def_file": self.def_file,
            "def_line": self.def_line,
            "inst_file": self.inst_file,
            "inst_line": self.inst_line,
            "parameters": [p.to_dict() for p in self.parameters],
            "ports": [p.to_dict() for p in self.ports],
            "gen_frames": [g.to_dict() for g in self.gen_frames],
            "unsupported_reasons": list(self.unsupported_reasons),
            "children": [c.to_dict() for c in self.children],
        }


@dataclass
class ModuleDefInfo:
    name: str
    file_path: str
    byte_start: int
    byte_end: int
    header_start: int
    header_end: int
    name_start: int
    name_end: int
    is_ansi: bool
    leading_directives: List[str] = field(default_factory=list)
    shared_file: bool = False
    sibling_modules: List[str] = field(default_factory=list)
    parameters: List[ParamInfo] = field(default_factory=list)
    ports: List[PortInfo] = field(default_factory=list)
    endmodule_name_start: Optional[int] = None
    endmodule_name_end: Optional[int] = None
    has_param_port_list: bool = False
    param_insert_offset: Optional[int] = None
    body_param_decls: List[str] = field(default_factory=list)
    body_port_decls: List[str] = field(default_factory=list)
    file_has_package: bool = False

    def to_dict(self) -> Dict[str, Any]:
        return {
            "name": self.name,
            "file_path": self.file_path,
            "byte_start": self.byte_start,
            "byte_end": self.byte_end,
            "header_start": self.header_start,
            "header_end": self.header_end,
            "name_start": self.name_start,
            "name_end": self.name_end,
            "is_ansi": self.is_ansi,
            "leading_directives": list(self.leading_directives),
            "shared_file": self.shared_file,
            "sibling_modules": list(self.sibling_modules),
            "parameters": [p.to_dict() for p in self.parameters],
            "ports": [p.to_dict() for p in self.ports],
        }


@dataclass
class DesignAnalysis:
    top_module: str
    filelist: FilelistPlan
    root: InstanceNode
    instances_by_path: Dict[str, InstanceNode]
    module_defs: Dict[str, ModuleDefInfo]
    diagnostics: List[Dict[str, Any]] = field(default_factory=list)
    max_depth: Optional[int] = None
    lenient_elab: bool = False
    blackbox_modules: List[str] = field(default_factory=list)

    def to_dict(self) -> Dict[str, Any]:
        return {
            "top_module": self.top_module,
            "filelist": self.filelist.to_dict(),
            "root": self.root.to_dict(),
            "instance_count": len(self.instances_by_path),
            "leaf_count": sum(1 for n in self.instances_by_path.values() if n.is_leaf),
            "module_count": len(self.module_defs),
            "modules": {k: v.to_dict() for k, v in self.module_defs.items()},
            "diagnostics": list(self.diagnostics),
            "max_depth": self.max_depth,
            "lenient_elab": self.lenient_elab,
            "blackbox_modules": list(self.blackbox_modules),
        }


@dataclass
class TieOffRule:
    port_pattern: str
    value: str
    instance_pattern: str = "*"

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)


@dataclass
class TransformConfig:
    dummy: List[str] = field(default_factory=list)
    keep: List[str] = field(default_factory=list)
    conflict_policy: str = "reject"
    tie_off_rules: List[TieOffRule] = field(default_factory=list)

    def to_dict(self) -> Dict[str, Any]:
        return {
            "dummy": list(self.dummy),
            "keep": list(self.keep),
            "conflict_policy": self.conflict_policy,
            "tie_off_rules": [r.to_dict() for r in self.tie_off_rules],
        }


@dataclass
class ValidationIssue:
    code: str
    message: str
    paths: List[str] = field(default_factory=list)
    severity: str = "error"

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)


@dataclass
class ValidationResult:
    valid: bool
    errors: List[ValidationIssue] = field(default_factory=list)
    warnings: List[ValidationIssue] = field(default_factory=list)
    effective_dummy: List[str] = field(default_factory=list)
    explicit_keep: List[str] = field(default_factory=list)

    def to_dict(self) -> Dict[str, Any]:
        return {
            "valid": self.valid,
            "errors": [e.to_dict() for e in self.errors],
            "warnings": [w.to_dict() for w in self.warnings],
            "effective_dummy": list(self.effective_dummy),
            "explicit_keep": list(self.explicit_keep),
        }


@dataclass
class TransformResult:
    run_id: str
    workspace_dir: str
    rtl_f: str
    manifest_path: str
    top_module: str
    generated_files: List[str]
    instance_mapping: Dict[str, Dict[str, Any]]
    validation: ValidationResult
    post_check: Dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> Dict[str, Any]:
        return {
            "run_id": self.run_id,
            "workspace_dir": self.workspace_dir,
            "rtl_f": self.rtl_f,
            "manifest_path": self.manifest_path,
            "top_module": self.top_module,
            "generated_files": list(self.generated_files),
            "instance_mapping": dict(self.instance_mapping),
            "validation": self.validation.to_dict(),
            "post_check": dict(self.post_check),
        }


@dataclass
class VerifyResult:
    mode: str
    simulator: str
    passed: bool
    compile_ok: bool
    sim_ok: Optional[bool]
    exit_code: int
    duration_s: float
    summary: str
    compile_log: str = ""
    sim_log: str = ""
    command: List[str] = field(default_factory=list)

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)
