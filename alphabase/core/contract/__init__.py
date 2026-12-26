"""
core/contract/__init__.py -- the contract layer.

The contract is the only stable interface of this project. Downstream
consumers see canonical fields with an explicit caliber; they never see
akshare. When an upstream data source changes shape, the change is absorbed
by one adapter and the contract stays put.

Scope rule enforced by the contract:
    the store holds **source-observed facts only**. Fields that require manual
    entry, and fields that must be computed from other stored facts, are not
    part of the contract -- they are derived at read time by consumers.
"""

from .loader import load_contracts
from .models import (
    ContractError,
    DatasetSpec,
    FieldSpec,
    ProviderRef,
    ReasonCode,
)
from .registry import ContractRegistry
from .validation import validate

__all__ = [
    "ContractError",
    "ContractRegistry",
    "DatasetSpec",
    "FieldSpec",
    "ProviderRef",
    "ReasonCode",
    "load_contracts",
    "validate",
]
