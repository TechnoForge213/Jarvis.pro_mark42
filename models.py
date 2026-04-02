"""
Enterprise data models for identity, governance, connectors, and forecasting.
"""
from dataclasses import asdict, dataclass, field
from typing import Any, Dict, List, Optional


@dataclass
class Tenant:
    tenant_id: str
    name: str
    slug: str
    azure_tenant_id: Optional[str] = None
    created_at: str = ""
    settings: Dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)


@dataclass
class Workspace:
    workspace_id: str
    tenant_id: str
    name: str
    slug: str
    created_at: str = ""
    settings: Dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)


@dataclass
class UserMembership:
    membership_id: str
    user_id: str
    tenant_id: str
    workspace_id: Optional[str]
    role: str
    email: str
    display_name: str
    created_at: str = ""

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)


@dataclass
class AuthSession:
    session_token: str
    user_id: str
    email: str
    display_name: str
    tenant_id: str
    workspace_id: Optional[str]
    role: str
    provider: str
    expires_at: str
    created_at: str = ""
    last_seen_at: str = ""
    claims: Dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)


@dataclass
class AuditEvent:
    event_id: str
    tenant_id: Optional[str]
    workspace_id: Optional[str]
    user_id: Optional[str]
    action: str
    resource_type: str
    resource_id: Optional[str]
    status: str
    message: str
    metadata: Dict[str, Any] = field(default_factory=dict)
    created_at: str = ""

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)


@dataclass
class ApprovalEvent:
    approval_id: str
    tenant_id: Optional[str]
    workspace_id: Optional[str]
    user_id: Optional[str]
    action: str
    target: str
    status: str
    created_at: str = ""
    metadata: Dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)


@dataclass
class ConnectorSpec:
    connector_id: str
    provider: str
    name: str
    category: str
    maturity: str
    description: str
    supports_scheduling: bool
    supports_incremental_sync: bool
    status: str = "available"

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)


@dataclass
class ConnectorState:
    connector_id: str
    tenant_id: str
    workspace_id: Optional[str]
    provider: str
    status: str
    last_sync_at: Optional[str] = None
    next_sync_at: Optional[str] = None
    checkpoint: Dict[str, Any] = field(default_factory=dict)
    config: Dict[str, Any] = field(default_factory=dict)
    error_text: Optional[str] = None

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)


@dataclass
class SyncJob:
    job_id: str
    connector_id: str
    tenant_id: str
    workspace_id: Optional[str]
    status: str
    started_at: str
    finished_at: Optional[str] = None
    summary: Dict[str, Any] = field(default_factory=dict)
    error_text: Optional[str] = None

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)


@dataclass
class IngestedDocument:
    document_id: str
    tenant_id: str
    workspace_id: Optional[str]
    connector_id: Optional[str]
    source_type: str
    source_id: str
    title: str
    path: Optional[str]
    checksum: str
    version_tag: str
    metadata: Dict[str, Any] = field(default_factory=dict)
    created_at: str = ""
    updated_at: str = ""

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)


@dataclass
class ForecastRequest:
    target_id: str
    target_name: str
    horizon_days: int = 30
    tenant_id: Optional[str] = None
    workspace_id: Optional[str] = None
    macro_factors: Dict[str, float] = field(default_factory=dict)
    series: List[float] = field(default_factory=list)
    benchmark_series: List[float] = field(default_factory=list)
    profile_id: str = "industry-probabilistic-v1"

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)


@dataclass
class BacktestReport:
    standard: str
    horizon_days: int
    windows_evaluated: int
    directional_hit_rate: float
    brier_score: float
    calibration_error: float
    coverage_ratio: float
    note: str

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)


@dataclass
class ForecastResult:
    forecast_id: str
    profile_id: str
    target_id: str
    target_name: str
    direction: str
    confidence: float
    expected_return_low: float
    expected_return_base: float
    expected_return_high: float
    feature_summary: List[str]
    risk_text: str
    backtest: BacktestReport
    created_at: str = ""

    def to_dict(self) -> Dict[str, Any]:
        payload = asdict(self)
        payload["backtest"] = self.backtest.to_dict()
        return payload


@dataclass
class ForecastModelProfile:
    profile_id: str
    name: str
    description: str
    supported_targets: List[str]
    standard: str

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)
