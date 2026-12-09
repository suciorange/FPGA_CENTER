"""Generic SystemVerilog instance-hierarchy Keep/Dummy RTL engine."""

from __future__ import annotations

from .analyzer import analyze_plan, analyze_project
from .dummy_gen import (
    compute_tie_off_fingerprint,
    dummy_module_name,
    generate_dispatch_wrapper,
    generate_dummy_module,
    resolve_port_tie_offs,
)
from .filelist import parse_filelist, write_relocated_filelist
from .models import (
    AnalysisError,
    DesignAnalysis,
    FilelistError,
    FilelistPlan,
    GenFrame,
    InstanceNode,
    InstSyntaxRef,
    ModuleDefInfo,
    ParamInfo,
    PortInfo,
    RTLEngineError,
    TieOffRule,
    TransformConfig,
    TransformResult,
    ValidationError,
    ValidationIssue,
    ValidationResult,
    VerifyResult,
)
from .regression import run_case_suite
from .transformer import transform_design
from .validator import validate_config
from .verifier import detect_tools, verify_structural, verify_workspace

__all__ = [
    "AnalysisError",
    "DesignAnalysis",
    "FilelistError",
    "FilelistPlan",
    "GenFrame",
    "InstanceNode",
    "InstSyntaxRef",
    "ModuleDefInfo",
    "ParamInfo",
    "PortInfo",
    "RTLEngineError",
    "TieOffRule",
    "TransformConfig",
    "TransformResult",
    "ValidationError",
    "ValidationIssue",
    "ValidationResult",
    "VerifyResult",
    "analyze_plan",
    "analyze_project",
    "compute_tie_off_fingerprint",
    "detect_tools",
    "dummy_module_name",
    "generate_dispatch_wrapper",
    "generate_dummy_module",
    "parse_filelist",
    "resolve_port_tie_offs",
    "run_case_suite",
    "transform_design",
    "validate_config",
    "verify_structural",
    "verify_workspace",
    "write_relocated_filelist",
]
