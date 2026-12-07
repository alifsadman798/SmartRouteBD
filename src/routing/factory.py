from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from datetime import datetime

from sqlalchemy.orm import Session

from src.bus.router import bus_trip
from src.multimodal.engine import multimodal_trips
from src.shared.models import RouteOption
from src.train.router import train_trip


# ==================================================
# 0. TYPED CONTEXT (replaces untyped **options)
# ==================================================

@dataclass(frozen=True)
class RouteContext:
    """
    All preloaded data a provider may need. Every provider receives the
    same object and takes only the fields it uses, so all providers are
    fully interchangeable (Liskov Substitution).
    """
    district_edges: list = field(default_factory=list)
    schedules_by_pair: dict = field(default_factory=dict)
    train_services: list = field(default_factory=list)
    stops_by_train: dict = field(default_factory=dict)
    origin_station: str | None = None
    destination_station: str | None = None


# ==================================================
# 1. PRODUCT: Common Route Provider Interface
# ==================================================

class RouteProvider(ABC):

    @abstractmethod
    def find_routes(
        self,
        session: Session,
        origin: str,
        destination: str,
        requested: datetime,
        context: RouteContext,
    ) -> list[RouteOption]:
        pass


# ==================================================
# 2. CONCRETE PRODUCTS
# ==================================================

class BusRouteProvider(RouteProvider):

    def find_routes(self, session, origin, destination, requested, context):
        trip = bus_trip(
            session,
            origin,
            destination,
            requested,
            district_edges=context.district_edges,
            schedules_by_pair=context.schedules_by_pair,
        )
        # bus_trip returns (RouteOption, departure, arrival) or None.
        return [trip[0]] if trip else []


class TrainRouteProvider(RouteProvider):

    def find_routes(self, session, origin, destination, requested, context):
        trip = train_trip(
            session,
            origin,
            destination,
            requested,
            origin_station=context.origin_station,
            destination_station=context.destination_station,
            services=context.train_services,
            stops_by_train=context.stops_by_train,
        )
        # train_trip returns (RouteOption, departure, arrival) or None.
        return [trip[0]] if trip else []


class MultimodalRouteProvider(RouteProvider):

    def find_routes(self, session, origin, destination, requested, context):
        return multimodal_trips(
            session,
            origin,
            destination,
            requested,
            origin_station=context.origin_station,
            destination_station=context.destination_station,
            district_edges=context.district_edges,
            schedules_by_pair=context.schedules_by_pair,
            train_services=context.train_services,
            stops_by_train=context.stops_by_train,
        )


# ==================================================
# 3. CREATOR: Factory Method
# ==================================================

class RouteProviderFactory(ABC):

    #: key used by the orchestrator to find this factory's result
    kind: str = ""

    @abstractmethod
    def create_provider(self) -> RouteProvider:
        """Factory method: subclasses decide which provider to build."""

    def find_routes(self, session, origin, destination, requested, context):
        provider = self.create_provider()
        return provider.find_routes(
            session, origin, destination, requested, context
        )


# ==================================================
# 4. CONCRETE CREATORS
# ==================================================

class BusRouteFactory(RouteProviderFactory):
    kind = "bus"

    def create_provider(self) -> RouteProvider:
        return BusRouteProvider()


class TrainRouteFactory(RouteProviderFactory):
    kind = "train"

    def create_provider(self) -> RouteProvider:
        return TrainRouteProvider()


class MultimodalRouteFactory(RouteProviderFactory):
    kind = "multimodal"

    def create_provider(self) -> RouteProvider:
        return MultimodalRouteProvider()


# ==================================================
# 5. REGISTRY (add a new transport mode here only)
# ==================================================

ROUTE_FACTORIES: list[RouteProviderFactory] = [
    BusRouteFactory(),
    TrainRouteFactory(),
    MultimodalRouteFactory(),
]