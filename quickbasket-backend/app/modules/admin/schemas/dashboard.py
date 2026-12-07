
from datetime import date, datetime
from decimal import Decimal
from typing import Optional

from pydantic import BaseModel


class DashboardStats(BaseModel):
    totalRevenue: Decimal = Decimal("0.00")
    activeOrders: int = 0
    pendingApprovalMerchants: int = 0
    openIssues: int = 0
    totalCustomers: int = 0
    totalMerchants: int = 0
    deliveredToday: int = 0
    platformHealth: str = "healthy"


class OrderVolumeItem(BaseModel):
    date: date
    orders: int = 0
    revenue: Decimal = Decimal("0.00")


class ReviewQueueItem(BaseModel):
    id: str
    type: str
    title: str
    subtitle: Optional[str] = None
    severity: str = "normal"
    timestamp: datetime
    link: Optional[str] = None


class RecentOrderItem(BaseModel):
    id: str
    customerName: str
    totalAmount: Decimal
    status: str
    placedAt: datetime
    itemsCount: int = 0


class PlatformHealth(BaseModel):
    apiStatus: str = "healthy"
    databaseStatus: str = "healthy"
    paymentGatewayStatus: str = "unknown"
    errorRatePercent: float = 0.0
    uptimePercent: float = 100.0


class DashboardData(BaseModel):
    stats: DashboardStats
    orderVolume: list[OrderVolumeItem] = []
    reviewQueue: list[ReviewQueueItem] = []
    recentOrders: list[RecentOrderItem] = []
    platformHealth: PlatformHealth


class DashboardResponse(BaseModel):
    message: str = "Dashboard data retrieved successfully"
    data: DashboardData
