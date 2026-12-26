"""Response types generated from the OpenAPI spec by scripts/gen_types.py. Do not edit by hand; `--check` in CI fails on drift."""
from __future__ import annotations

from typing import Any, Dict, List, Literal, Optional, TypedDict, Union


Currency = Literal['USD', 'EUR', 'GBP']


class MoneyMinor(TypedDict):
    currency: Currency
    amountMinor: str


ProductScope = str


class BillingAccountMonthToDateItem(TypedDict):
    productScope: ProductScope
    spend: MoneyMinor


class _BillingAccountUpcomingRenewalsRequired(TypedDict):
    count: int
    total: MoneyMinor


class BillingAccountUpcomingRenewals(_BillingAccountUpcomingRenewalsRequired, total=False):
    nextAt: Optional[str]


class MoneyDecimal(TypedDict):
    currency: Currency
    amount: str


class _CreditGrantRequired(TypedDict):
    id: str
    kind: Literal['TRIAL', 'PLAN', 'PROMO', 'GOODWILL']
    balance: MoneyMinor
    scope: List[ProductScope]


class CreditGrant(_CreditGrantRequired, total=False):
    expiresAt: Optional[str]


class _BillingAccountRequired(TypedDict):
    currencyLocked: bool
    state: Literal['OK', 'LOW', 'ZERO_GRACE', 'DEPLETED']
    available: MoneyMinor
    purchased: MoneyMinor
    grants: List[CreditGrant]
    unpostedUsage: MoneyDecimal
    burnPerHour: MoneyDecimal
    monthToDate: List[BillingAccountMonthToDateItem]
    upcomingRenewals: BillingAccountUpcomingRenewals
    autoPay: bool
    frozen: bool
    trustTier: int
    status: Literal['ACTIVE', 'CLOSING', 'CLOSED']
    access: Literal['OPEN', 'PAYMENT_HOLD', 'SUSPENDED', 'CLOSING', 'CLOSED']
    suspendedReason: Optional[Literal['ABUSE', 'INVOICE_OVERDUE', 'SANCTIONS']]


class BillingAccount(_BillingAccountRequired, total=False):
    currency: Union[Currency, Any]
    runwayHours: Optional[int]
    frozenReason: Optional[Literal['DISPUTE', 'FRAUD_WARNING', 'ADMIN']]


class BillingStatusStartNow(TypedDict):
    applies: bool
    wordingVersion: str


class _BillingStatusRequired(TypedDict):
    state: Literal['OK', 'LOW', 'ZERO_GRACE', 'DEPLETED']
    startNow: BillingStatusStartNow


class BillingStatus(_BillingStatusRequired, total=False):
    banner: Optional[Literal['suspended', 'closing', 'frozen', 'depleted', 'recharge_needs_approval', 'unpaid_invoice', 'low_balance']]
    actionUrl: Optional[str]


class BuildLogsDataItem(TypedDict):
    at: str
    level: str
    message: str


class BuildLogs(TypedDict):
    data: List[BuildLogsDataItem]
    nextCursor: Optional[str]


class _CiJobRequired(TypedDict):
    id: str
    status: Literal['queued', 'booting', 'running', 'succeeded', 'failed', 'canceled', 'killed']
    size: Literal['2vcpu', '4vcpu', '8vcpu', '16vcpu', '2vcpu-windows', '4vcpu-windows', '8vcpu-windows']
    system: Literal['linux', 'windows']
    image: Optional[Literal['ubuntu-24.04', 'ubuntu-26.04']]
    billingMode: Literal['payg', 'slot']
    queuedAt: str
    billedSeconds: int


class CiJob(_CiJobRequired, total=False):
    repository: Optional[str]
    workflow: Optional[str]
    workflowVersion: Optional[str]
    jobName: Optional[str]
    event: Optional[str]
    githubRunUrl: Optional[str]
    endReason: Optional[Literal['completed', 'boot_failed', 'idle_timeout', 'hard_timeout', 'balance_depleted', 'spend_cap', 'abuse', 'admin', 'uninstalled', 'host_failure', 'public_repository']]
    runnerStartedAt: Optional[str]
    startedAt: Optional[str]
    endedAt: Optional[str]
    cost: Union[MoneyDecimal, Any]
    imageVersion: Optional[str]


class CiJobPage(TypedDict):
    data: List[CiJob]
    nextCursor: Optional[str]


class CiUsageRowsItem(TypedDict):
    key: str
    jobs: int
    billedSeconds: int
    slotSeconds: int
    amount: MoneyDecimal


class CiUsage(TypedDict):
    currency: Currency
    total: MoneyDecimal
    slotSecondsUsed: int
    rows: List[CiUsageRowsItem]


class ExecResult(TypedDict):
    exitCode: int
    stdout: str
    stderr: str
    truncated: bool
    durationMs: int


class FileListEntriesItem(TypedDict):
    name: str
    path: str
    type: Literal['file', 'dir', 'symlink']
    size: int
    mode: str
    modifiedAt: str


class FileList(TypedDict):
    entries: List[FileListEntriesItem]


class _ImageRequired(TypedDict):
    id: str
    slug: str
    name: str
    kind: Literal['OS', 'STARTER']
    osFamily: Literal['LINUX', 'WINDOWS']
    version: str
    byol: bool
    minDiskGb: int
    defaultPorts: List[str]


class Image(_ImageRequired, total=False):
    notice: Optional[str]


class IpAddressUnpaid(TypedDict):
    invoiceId: str
    amountDue: MoneyMinor
    nextStep: Literal['warning', 'delete']
    nextStepAt: str


class _IpAddressRequired(TypedDict):
    id: str
    address: str
    version: Literal['4', '6']
    kind: Literal['primary', 'extra']
    location: str
    createdAt: str


class IpAddress(_IpAddressRequired, total=False):
    vmId: Optional[str]
    reverseDns: Optional[str]
    price: Union[MoneyMinor, Any]
    unpaid: Optional[IpAddressUnpaid]
    subscriptionId: Optional[str]


class _LocationRequired(TypedDict):
    code: str
    name: str
    countryCode: str
    available: bool


class Location(_LocationRequired, total=False):
    unavailableSince: Optional[str]
    extraIpv4Prices: List[MoneyMinor]


Meter = str


class _OrganizationRequired(TypedDict):
    id: str
    name: str
    slug: str
    plan: Literal['trial', 'payg', 'builder', 'scale']
    cardVerified: bool
    status: Literal['active', 'closing', 'closed']
    createdAt: str


class Organization(_OrganizationRequired, total=False):
    currency: Union[Currency, Any]


class PaymentReceipt(TypedDict):
    id: str
    number: str


class PaymentPresentment(TypedDict):
    currency: str
    amountMinor: str


class _PaymentRequired(TypedDict):
    id: str
    kind: Literal['TOPUP', 'AUTO_RECHARGE', 'RENEWAL_CHARGE', 'TRIAL_VERIFY']
    method: Literal['card', 'crypto', 'manual']
    status: Literal['CREATED', 'PENDING', 'PROCESSING', 'REQUIRES_ACTION', 'HELD', 'SUCCEEDED', 'FAILED', 'EXPIRED', 'CANCELED']
    amount: MoneyMinor
    credited: MoneyMinor
    createdAt: str
    updatedAt: str


class Payment(_PaymentRequired, total=False):
    paymentMethodType: Optional[str]
    brand: Optional[str]
    last4: Optional[str]
    receipt: Optional[PaymentReceipt]
    presentment: Optional[PaymentPresentment]
    invoiceId: Optional[str]
    failureCode: Optional[str]
    failureMessage: Optional[str]
    cancelUntil: Optional[str]
    cancellationWaivedAt: Optional[str]
    processingCompletesAt: Optional[str]


class PortListPortsItem(TypedDict):
    port: int
    url: str
    public: bool


class PortList(TypedDict):
    ports: List[PortListPortsItem]


ProductCode = str


class SandboxEgress(TypedDict):
    allow: List[str]
    deny: List[str]


class _SandboxRequired(TypedDict):
    id: str
    status: Literal['starting', 'running', 'pausing', 'paused', 'resuming', 'killed', 'failed']
    template: str
    templateId: str
    vcpu: int
    memoryMib: int
    diskMib: int
    region: str
    metadata: Dict[str, str]
    createdAt: str
    onTimeout: Literal['kill', 'pause']
    autoResume: bool
    domain: str
    previewUrlTemplate: str
    publicPreviews: bool
    internetAccess: bool
    egress: SandboxEgress
    hourlyRate: MoneyDecimal
    accruedCost: MoneyDecimal


class Sandbox(_SandboxRequired, total=False):
    startedAt: Optional[str]
    pausedAt: Optional[str]
    endsAt: Optional[str]
    pauseReason: Optional[Literal['user', 'timeout', 'balance_depleted', 'spend_cap', 'abuse_review']]
    retainUntil: Optional[str]


class SandboxLimitsLimits(TypedDict):
    concurrentSandboxes: int
    maxVcpu: int
    maxMemoryMib: int
    maxRunSeconds: int
    diskMib: int
    pausedKept: int
    pausedRetentionDays: int
    customTemplates: int
    concurrentBuilds: int
    totalRunningVcpu: int


class SandboxLimitsUsage(TypedDict):
    runningSandboxes: int
    runningVcpu: int
    pausedSandboxes: int
    customTemplates: int


class _SandboxLimitsSizesItemRequired(TypedDict):
    vcpu: int
    memoryMib: int
    default: bool


class SandboxLimitsSizesItem(_SandboxLimitsSizesItemRequired, total=False):
    hourlyRate: MoneyDecimal


class _SandboxLimitsRequired(TypedDict):
    plan: Literal['trial', 'payg', 'builder', 'scale']
    limits: SandboxLimitsLimits
    usage: SandboxLimitsUsage


class SandboxLimits(_SandboxLimitsRequired, total=False):
    sizes: List[SandboxLimitsSizesItem]


class SandboxPage(TypedDict):
    data: List[Sandbox]
    nextCursor: Optional[str]


class _SandboxSessionRequired(TypedDict):
    agentUrl: str
    agentToken: str
    expiresAt: str


class SandboxSession(_SandboxSessionRequired, total=False):
    trafficToken: Optional[str]


class _SandboxTemplateRequired(TypedDict):
    id: str
    name: str
    aliases: List[str]
    public: bool
    defaultVcpu: int
    defaultMemoryMib: int
    minMemoryMib: int
    maxMemoryMib: int
    maxVcpu: int
    diskMib: int
    status: Literal['building', 'ready', 'failed']
    createdAt: str
    updatedAt: str


class SandboxTemplate(_SandboxTemplateRequired, total=False):
    lastUsedAt: Optional[str]


class _TemplateBuildRequired(TypedDict):
    id: str
    status: Literal['waiting', 'building', 'ready', 'error']
    createdAt: str


class TemplateBuild(_TemplateBuildRequired, total=False):
    finishedAt: Optional[str]
    error: Optional[str]


class SandboxTemplateDetail(SandboxTemplate):
    builds: List[TemplateBuild]


class SandboxUsageRowsItem(TypedDict):
    key: str
    vcpuSeconds: str
    gibSeconds: str
    snapshotGbHours: str
    amount: MoneyDecimal


class SandboxUsage(TypedDict):
    currency: Currency
    total: MoneyDecimal
    rows: List[SandboxUsageRowsItem]


class SandboxWithToken(Sandbox):
    agentToken: str


class _SpendCapRequired(TypedDict):
    id: str
    scope: Literal['ORG', 'PRODUCT']
    period: Literal['DAY', 'MONTH']
    limit: MoneyMinor
    action: Literal['PAUSE', 'NOTIFY']
    alertPercents: List[int]
    currentPeriodStart: str
    spent: MoneyMinor


class SpendCap(_SpendCapRequired, total=False):
    productScope: Union[ProductScope, Any]
    reachedAt: Optional[str]


class SpendCapList(TypedDict):
    data: List[SpendCap]


class SubscriptionServerSize(TypedDict):
    plan: Optional[str]
    vcpu: int
    ramMb: int
    diskGb: int


class SubscriptionAddOnsItem(TypedDict):
    code: str
    quantity: int
    price: MoneyMinor


class _SubscriptionPendingChangeRequired(TypedDict):
    effectiveAt: str


class SubscriptionPendingChange(_SubscriptionPendingChangeRequired, total=False):
    planCode: Optional[str]
    quantity: Optional[int]


class _SubscriptionRequired(TypedDict):
    id: str
    productCode: ProductCode
    planCode: str
    description: str
    quantity: int
    unitPrice: MoneyMinor
    addOns: List[SubscriptionAddOnsItem]
    periodTotal: MoneyMinor
    status: Literal['ACTIVE', 'PAST_DUE', 'CANCEL_AT_PERIOD_END', 'CANCELLED']
    currentPeriodStart: str
    currentPeriodEnd: str


class Subscription(_SubscriptionRequired, total=False):
    resourceRef: Optional[str]
    resourceName: Optional[str]
    serverSize: Optional[SubscriptionServerSize]
    nextRenewalAt: Optional[str]
    cancelUntil: Optional[str]
    pendingChange: Optional[SubscriptionPendingChange]


class SubscriptionCancellationCancelled(TypedDict):
    requestedAt: str
    refundDueAt: str
    refund: MoneyMinor
    toBalance: MoneyMinor


class _SubscriptionCancellationRequired(TypedDict):
    eligible: bool
    reason: Optional[Literal['not_a_consumer', 'period_ended', 'not_paid', 'already_cancelled', 'account_blocked']]
    until: str
    fullRefund: bool
    paid: MoneyMinor
    used: MoneyMinor
    refund: MoneyMinor
    toBalance: MoneyMinor
    refundWithinDays: int
    cancelled: Optional[SubscriptionCancellationCancelled]


class SubscriptionCancellation(_SubscriptionCancellationRequired, total=False):
    usedBasis: Optional[Literal['days', 'credit', 'minutes']]
    usedDays: Optional[int]


class _UsageSummaryRowsItemRequired(TypedDict):
    key: str
    productScope: ProductScope
    quantity: str
    amount: MoneyDecimal


class UsageSummaryRowsItem(_UsageSummaryRowsItemRequired, total=False):
    meter: Union[Meter, Any]
    unit: Optional[str]


UsageSummary = TypedDict('UsageSummary', {'currency': Currency, 'from': str, 'to': str, 'groupBy': Literal['day', 'product', 'meter', 'resource'], 'total': MoneyDecimal, 'rows': List[UsageSummaryRowsItem]})


class VmImage(TypedDict):
    id: str
    slug: str
    name: str


class VmPrivateNetwork(TypedDict):
    networkId: str
    ip: str


class VmUnpaid(TypedDict):
    invoiceId: str
    amountDue: MoneyMinor
    nextStep: Literal['power_off', 'warning', 'delete']
    nextStepAt: str


class _VmIpRequired(TypedDict):
    id: str
    address: str
    version: Literal['4', '6']
    kind: Literal['primary', 'extra']


class VmIp(_VmIpRequired, total=False):
    reverseDns: Optional[str]


class _VmRequired(TypedDict):
    id: str
    name: str
    hostname: str
    status: Literal['PROVISIONING', 'RUNNING', 'STOPPED', 'SUSPENDED', 'REBUILDING', 'UPGRADING', 'ERROR', 'DELETED']
    lifecycle: Literal['ACTIVE', 'ENDING', 'SUSPENDED', 'RECENTLY_DELETED']
    planCode: str
    vcpu: int
    memoryMib: int
    diskGb: int
    location: str
    osFamily: Literal['LINUX', 'WINDOWS']
    ips: List[VmIp]
    firewallIds: List[str]
    backupAddOn: bool
    protected: bool
    labels: Dict[str, str]
    price: MoneyMinor
    createdAt: str


class Vm(_VmRequired, total=False):
    locationUnavailableSince: Optional[str]
    image: Optional[VmImage]
    privateNetwork: Optional[VmPrivateNetwork]
    joinableNetworkIds: List[str]
    isoMounted: Optional[str]
    subscriptionId: Optional[str]
    nextRenewalAt: Optional[str]
    unpaid: Optional[VmUnpaid]
    busyAction: Optional[str]


class VmActionError(TypedDict):
    code: str
    message: str


class _VmActionRequired(TypedDict):
    id: str
    vmId: str
    type: Literal['create', 'start', 'stop', 'restart', 'rebuild', 'resize', 'reset_password', 'backup', 'restore', 'snapshot', 'rollback', 'mount_iso', 'unmount_iso', 'attach_network', 'detach_network', 'delete', 'check_licence', 'enter_licence']
    status: Literal['queued', 'running', 'succeeded', 'failed']
    createdAt: str


class VmAction(_VmActionRequired, total=False):
    progress: Optional[int]
    error: Optional[VmActionError]
    startedAt: Optional[str]
    completedAt: Optional[str]


class VmActionAccepted(TypedDict):
    vm: Vm
    action: VmAction


class VmActionPage(TypedDict):
    data: List[VmAction]
    nextCursor: Optional[str]


class VmPage(TypedDict):
    data: List[Vm]
    nextCursor: Optional[str]


class VmPlanLocationsItem(TypedDict):
    code: str
    available: bool


class VmPlan(TypedDict):
    code: str
    name: str
    family: Literal['standard', 'compute', 'memory']
    vcpu: int
    memoryMib: int
    diskGb: int
    bandwidthTb: int
    price: MoneyMinor
    backupAddOnPrice: MoneyMinor
    locations: List[VmPlanLocationsItem]
