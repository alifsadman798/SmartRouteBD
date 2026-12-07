import logging
from abc import ABC, abstractmethod

from sqlalchemy import select
from sqlalchemy.orm import Session

from src.data.graph import shortest_path
from src.database.models import (
    DistrictEdge,
    FavouriteRoute,
    Notification,
    TrainService,
    TrainStop,
    TransportDisruption,
)
from src.train.corridors import train_traverses_district

logger = logging.getLogger(__name__)


class DisruptionObserver(ABC):
    """Observer interface: every reaction to a disruption event implements this."""

    @abstractmethod
    def update(
        self,
        event: str,
        disruption: TransportDisruption,
        session: Session,
        previous_status: str | None = None,
    ) -> None:
        pass


class DisruptionEventPublisher:
    """Subject: knows only the DisruptionObserver interface, never concrete observers."""

    def __init__(self):
        self._observers: list[DisruptionObserver] = []

    def attach(self, observer: DisruptionObserver) -> None:
        if observer not in self._observers:
            self._observers.append(observer)

    def detach(self, observer: DisruptionObserver) -> None:
        if observer in self._observers:
            self._observers.remove(observer)

    def notify(
        self,
        event: str,
        disruption: TransportDisruption,
        session: Session,
        previous_status: str | None = None,
    ) -> None:
        for observer in list(self._observers):
            try:
                observer.update(
                    event=event,
                    disruption=disruption,
                    session=session,
                    previous_status=previous_status,
                )
            except Exception:
                # The disruption is already committed; one failing observer
                # must not break the admin API or the other observers.
                session.rollback()
                logger.exception(
                    "Observer %s failed for event %s",
                    type(observer).__name__,
                    event,
                )


class DisruptionNotificationObserver(DisruptionObserver):

    def update(
        self,
        event: str,
        disruption: TransportDisruption,
        session: Session,
        previous_status: str | None = None,
    ) -> None:
        if disruption.status != "ACTIVE":
            return

        if event == "STATUS_CHANGED":
            # Only when the disruption newly becomes ACTIVE.
            if previous_status == "ACTIVE":
                return

        elif event != "SEGMENTS_UPDATED":
            # Unknown event: ignore.
            return

        self._notify_affected_favourite_routes(session, disruption)

    # ==================================================
    # 4. BUS PATH DETECTION
    # ==================================================

    @staticmethod
    def _bus_path(
        edges: list[DistrictEdge],
        origin: str,
        destination: str,
    ) -> list[str] | None:

        if origin.casefold() == destination.casefold():
            return None

        result = shortest_path(edges, origin, destination)

        if not result:
            return None

        path, distance = result

        if not path or distance <= 0:
            return None

        return path

    # ==================================================
    # 5. TRAIN PATH DETECTION
    # ==================================================

    @staticmethod
    def _train_paths(
        stops_by_train: dict[str, list[TrainStop]],
        services_by_train: dict[str, TrainService],
        origin: str,
        destination: str,
    ):

        paths = []

        origin_lower = origin.strip().casefold()
        destination_lower = destination.strip().casefold()

        for train_no, stops in stops_by_train.items():

            service = services_by_train.get(train_no)

            if service is None:
                continue

            origin_indices = [
                index
                for index, stop in enumerate(stops)
                if (
                    (stop.district_name or "").strip().casefold()
                    == origin_lower
                    or (stop.station or "").strip().casefold()
                    == origin_lower
                )
            ]

            destination_indices = [
                index
                for index, stop in enumerate(stops)
                if (
                    (stop.district_name or "").strip().casefold()
                    == destination_lower
                    or (stop.station or "").strip().casefold()
                    == destination_lower
                )
            ]

            for start_index in origin_indices:
                for end_index in destination_indices:

                    if start_index >= end_index:
                        continue

                    train_path = stops[start_index:end_index + 1]

                    paths.append(
                        (train_no, train_path, service)
                    )

        return paths

    # ==================================================
    # 6. CANDIDATE ROUTE GENERATION
    # ==================================================

    def _candidate_paths(
        self,
        origin: str,
        destination: str,
        edges: list[DistrictEdge],
        stops_by_train: dict[str, list[TrainStop]],
        services_by_train: dict[str, TrainService],
    ):

        candidates = []

        # --------------------------------------------------
        # A. Direct BUS route
        # --------------------------------------------------

        bus_path = self._bus_path(
            edges,
            origin,
            destination,
        )

        if bus_path:
            candidates.append([
                ("BUS", bus_path, None)
            ])

        # --------------------------------------------------
        # B. Direct TRAIN routes
        # --------------------------------------------------

        direct_train_paths = self._train_paths(
            stops_by_train,
            services_by_train,
            origin,
            destination,
        )

        for train_no, train_path, service in direct_train_paths:
            candidates.append([
                ("TRAIN", train_path, (train_no, service))
            ])

        # --------------------------------------------------
        # C. Possible train interchange locations
        # --------------------------------------------------

        interchanges = {
            stop.district_name.strip()
            for stops in stops_by_train.values()
            for stop in stops
            if stop.district_name
        }

        for interchange in interchanges:

            interchange_lower = interchange.casefold()

            if interchange_lower in (
                origin.casefold(),
                destination.casefold(),
            ):
                continue

            # ----------------------------------------------
            # BUS -> TRAIN
            # ----------------------------------------------

            first_bus = self._bus_path(
                edges,
                origin,
                interchange,
            )

            if first_bus:

                second_train_paths = self._train_paths(
                    stops_by_train,
                    services_by_train,
                    interchange,
                    destination,
                )

                for train_no, train_path, service in second_train_paths:

                    candidates.append([
                        ("BUS", first_bus, None),
                        ("TRAIN", train_path, (train_no, service)),
                    ])

            # ----------------------------------------------
            # TRAIN -> BUS
            # ----------------------------------------------

            first_train_paths = self._train_paths(
                stops_by_train,
                services_by_train,
                origin,
                interchange,
            )

            second_bus = self._bus_path(
                edges,
                interchange,
                destination,
            )

            if second_bus:

                for train_no, train_path, service in first_train_paths:

                    candidates.append([
                        ("TRAIN", train_path, (train_no, service)),
                        ("BUS", second_bus, None),
                    ])

        return candidates

    # ==================================================
    # 7. MATCH BUS DISRUPTION WITH BUS PATH
    # ==================================================

    @staticmethod
    def _bus_segment_matches(
        segment,
        path: list[str],
    ) -> bool:

        normalized_path = [
            str(node).strip().casefold()
            for node in path
        ]

        first = (
            segment.from_point.strip().casefold()
            if segment.from_point
            else None
        )

        second = (
            segment.to_point.strip().casefold()
            if segment.to_point
            else None
        )

        # Specific road edge: A <-> B
        if first and second:

            for index in range(len(normalized_path) - 1):

                left = normalized_path[index]
                right = normalized_path[index + 1]

                if (
                    left == first and right == second
                ) or (
                    left == second and right == first
                ):
                    return True

            return False

        # District-level road disruption
        if first:
            return first in normalized_path

        return False

    # ==================================================
    # 8. MATCH TRAIN DISRUPTION WITH TRAIN PATH
    # ==================================================

    @staticmethod
    def _train_segment_matches(
        segment,
        train_path: list[TrainStop],
        train_info,
    ) -> bool:

        if not train_path:
            return False

        station_names = {
            (stop.station or "").strip().casefold()
            for stop in train_path
        }

        district_names = {
            (stop.district_name or "").strip().casefold()
            for stop in train_path
            if stop.district_name
        }

        segment_id = (
            segment.affected_segment_id or ""
        ).strip().casefold()

        # ----------------------------------------------
        # Specific railway station disruption
        # ----------------------------------------------

        if segment_id.startswith("station:"):

            station = segment.affected_segment_id.split(
                ":",
                1,
            )[1].strip().casefold()

            return station in station_names

        # ----------------------------------------------
        # Railway corridor / district disruption
        # ----------------------------------------------

        if segment_id.startswith("corridor:"):

            district = (
                segment.from_point.strip()
                if segment.from_point
                else ""
            )

            if not district:
                return False

            if district.casefold() in district_names:
                return True

            # A train may pass through a district
            # without having a scheduled stop there.
            if train_info:

                train_no, service = train_info

                traverses, match_type = train_traverses_district(
                    train_no=train_no,
                    target_district=district,
                    from_district=service.from_district,
                    to_district=service.to_district,
                    scheduled_stop_districts={
                        stop.district_name
                        for stop in train_path
                        if stop.district_name
                    },
                )

                return bool(traverses)

            return False

        # ----------------------------------------------
        # Other station / district identifiers
        # ----------------------------------------------

        if segment.from_point:

            point = segment.from_point.strip().casefold()

            return (
                point in station_names
                or point in district_names
            )

        return False

    # ==================================================
    # 9. MATCH ANY AFFECTED SEGMENT WITH A ROUTE
    # ==================================================

    def _find_affected_segment(
        self,
        candidate_paths,
        affected_segments,
    ):

        for route_segments in candidate_paths:

            for mode, path, train_info in route_segments:

                for affected in affected_segments:

                    if affected.transport_mode != mode:
                        continue

                    if mode == "BUS":

                        matched = self._bus_segment_matches(
                            affected,
                            path,
                        )

                    elif mode == "TRAIN":

                        matched = self._train_segment_matches(
                            affected,
                            path,
                            train_info,
                        )

                    else:
                        matched = False

                    if matched:
                        return affected

        return None

    # ==================================================
    # 10. CREATE USER NOTIFICATIONS
    # ==================================================

    def _notify_affected_favourite_routes(
        self,
        session: Session,
        disruption: TransportDisruption,
    ) -> None:

        affected_segments = list(disruption.affected_segments)
        if not affected_segments:
            return

        favourite_routes = list(session.scalars(select(FavouriteRoute)).all())
        if not favourite_routes:
            return

        edges = list(session.scalars(select(DistrictEdge)).all())

        all_stops = list(
            session.scalars(
                select(TrainStop).order_by(TrainStop.train_no, TrainStop.stop_order)
            ).all()
        )
        stops_by_train: dict[str, list[TrainStop]] = {}
        for stop in all_stops:
            stops_by_train.setdefault(stop.train_no, []).append(stop)

        services_by_train = {
            s.train_no: s for s in session.scalars(select(TrainService)).all()
        }

        created = 0

        for favourite in favourite_routes:

            candidate_paths = self._candidate_paths(
                favourite.origin,
                favourite.destination,
                edges,
                stops_by_train,
                services_by_train,
            )

            matched = self._find_affected_segment(
                candidate_paths,
                affected_segments,
            )

            if matched is None:
                continue

            message = (
                f"Your favourite route "
                f"{favourite.origin} -> {favourite.destination} "
                f"may be affected by {disruption.title} "
                f"in {disruption.location_name}. "
                f"Affected section: {matched.segment_description}. "
                f"Disruption ID: {disruption.disruption_id}"
            )

            existing = session.scalar(
                select(Notification.id).where(
                    Notification.user_id == favourite.user_id,
                    Notification.notification_type == "disruption",
                    Notification.message == message,
                )
            )

            if existing:
                continue

            session.add(
                Notification(
                    user_id=favourite.user_id,
                    title="Disruption affecting your favourite route",
                    message=message,
                    notification_type="disruption",
                    is_read=False,
                )
            )
            created += 1

        if created:
            session.commit()


# ==================================================
# SINGLE SHARED PUBLISHER (register observers here)
# ==================================================

disruption_publisher = DisruptionEventPublisher()
disruption_publisher.attach(DisruptionNotificationObserver())