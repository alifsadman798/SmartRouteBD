from abc import ABC, abstractmethod
from typing import TYPE_CHECKING

from src.shared.enums import Preference

if TYPE_CHECKING:
    from src.shared.models import RouteOption


# ==================================================
# SHARED HELPERS (same formulas the orchestrator used)
# ==================================================

def _minutes_with_wait(route: "RouteOption") -> float:
    """Total journey minutes, falling back to travel + waiting time."""

    if route.total_journey_minutes is not None:
        return route.total_journey_minutes

    return route.travel_time.expected_minutes + route.waiting_minutes


def _minutes_without_wait(route: "RouteOption") -> float:
    """Total journey minutes, falling back to travel time only."""

    if route.total_journey_minutes is not None:
        return route.total_journey_minutes

    return route.travel_time.expected_minutes


# ==================================================
# 1. STRATEGY INTERFACE
# ==================================================

class RankingStrategy(ABC):
    """
    One ranking policy = two sort keys:
    - multimodal_key: picks the single best multimodal option
    - ranking_key:    orders the final list shown to the user
    """

    @abstractmethod
    def multimodal_key(self, route: "RouteOption") -> tuple:
        pass

    @abstractmethod
    def ranking_key(self, route: "RouteOption") -> tuple:
        pass


# ==================================================
# 2. CONCRETE STRATEGIES
# ==================================================

class CheapestStrategy(RankingStrategy):

    def multimodal_key(self, route):
        return (route.fare_bdt, _minutes_with_wait(route), route.distance_km)

    def ranking_key(self, route):
        return (route.fare_bdt, _minutes_without_wait(route))


class FastestStrategy(RankingStrategy):

    def multimodal_key(self, route):
        return (_minutes_with_wait(route), route.fare_bdt, route.distance_km)

    def ranking_key(self, route):
        return (_minutes_with_wait(route), route.fare_bdt)


class ShortestStrategy(RankingStrategy):

    def multimodal_key(self, route):
        return (route.distance_km, _minutes_with_wait(route), route.fare_bdt)

    def ranking_key(self, route):
        return (route.distance_km, _minutes_without_wait(route))


class BalancedStrategy(RankingStrategy):
    """Default policy (BALANCED or any unknown preference)."""

    def multimodal_key(self, route):
        return (_minutes_with_wait(route), route.fare_bdt, route.distance_km)

    def ranking_key(self, route):
        return (_minutes_with_wait(route), route.fare_bdt)


# ==================================================
# 3. STRATEGY SELECTION
# ==================================================

_STRATEGIES: dict[Preference, RankingStrategy] = {
    Preference.CHEAPEST: CheapestStrategy(),
    Preference.FASTEST: FastestStrategy(),
    Preference.SHORTEST: ShortestStrategy(),
    Preference.BALANCED: BalancedStrategy(),
}

_DEFAULT_STRATEGY = BalancedStrategy()


def get_ranking_strategy(preference: Preference) -> RankingStrategy:
    return _STRATEGIES.get(preference, _DEFAULT_STRATEGY)