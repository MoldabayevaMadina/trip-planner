from dataclasses import asdict
from datetime import timedelta

from django.db import DatabaseError, connection, transaction
from django.db.models import Count, IntegerField, ProtectedError, Q, Value
from django.shortcuts import get_object_or_404
from django.utils import timezone
from drf_spectacular.utils import OpenApiParameter, extend_schema, inline_serializer
from rest_framework import generics, serializers, status
from rest_framework.decorators import api_view, permission_classes
from rest_framework.exceptions import APIException, NotAuthenticated, ValidationError
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response

from . import filters
from .models import Country, Day, Place, Trip, Visit
from .pagination import StandardPagination
from .serializers import (CountrySerializer, DaySerializer, DayShortSerializer, PlaceSerializer,
                          PopularPlaceSerializer, TripCopySerializer, TripSerializer,
                          VisitCreateSerializer, VisitSerializer)
from .services import ExternalServiceError, geocode, refresh_weather, suggest_places


class ServiceUnavailable(APIException):
    status_code = status.HTTP_503_SERVICE_UNAVAILABLE
    default_detail = "External service is unavailable, try again later."


class Conflict(APIException):
    status_code = status.HTTP_409_CONFLICT
    default_detail = "The object is used by other objects and can't be deleted."


def geocode_or_error(query, field):
    """Geocode or stop the request with a clear error for the client."""
    try:
        result = geocode(query)
    except ExternalServiceError:
        raise ServiceUnavailable("Geocoding service is unavailable. Try again later.")
    if result is None:
        raise ValidationError({field: f'Couldn\'t find "{query}" on the map.'})
    return result


def country_from(geo):
    """Find the country of a geocoding result in our table, or create it the first time."""
    if not geo.country_code:
        return None
    country, _ = Country.objects.get_or_create(code=geo.country_code, defaults={"name": geo.country})
    return country


TRIP_STATUSES = ["upcoming", "current", "past"]
TRIP_ORDERING = ["start_date", "-start_date", "title", "-title", "city", "-city", "created_at", "-created_at"]
PLACE_ORDERING = ["name", "-name", "category", "-category", "created_at", "-created_at"]
COUNTRY_ORDERING = ["name", "-name", "code", "-code", "trips_count", "-trips_count"]

PAGE_PARAMETERS = [
    OpenApiParameter("page", int, description="Page number, starts from 1"),
    OpenApiParameter("page_size", int, description="Items per page, 1–50 (default 10)"),
]


def trips_queryset():
    """Trips with their country (JOIN) and the number of planned places (COUNT) in one query."""
    # order_by is needed: Meta.ordering is not used in queries with GROUP BY (annotate + Count)
    return (Trip.objects.select_related("country")
            .annotate(visits_count=Count("days__visits"))
            .order_by("start_date", "id"))


def my_trips(request):
    """Only the trips of the logged-in user. Trips of other users are invisible: asking for them gives 404."""
    return trips_queryset().filter(owner=request.user)


# ---------- Trips ----------

@extend_schema(parameters=[
    OpenApiParameter("city", str, description="City contains the text, e.g. ist"),
    OpenApiParameter("country", str, description="Country ISO code, e.g. TR"),
    OpenApiParameter("visa_free", bool, description="Only trips to visa-free (true) or visa (false) countries"),
    OpenApiParameter("date", str, description="Trips that go on this date, YYYY-MM-DD"),
    OpenApiParameter("date_from", str, description="Period start, YYYY-MM-DD: trips that end on or after it"),
    OpenApiParameter("date_to", str, description="Period end, YYYY-MM-DD: trips that start on or before it"),
    OpenApiParameter("search", str, description="Search in title and city"),
    OpenApiParameter("status", str, enum=TRIP_STATUSES, description="Compared with today"),
    OpenApiParameter("ordering", str, enum=TRIP_ORDERING, description="Sort order, - means descending"),
    *PAGE_PARAMETERS,
])
class TripListCreate(generics.ListCreateAPIView):
    """GET /api/trips/ — my trips: filters, search, sorting, pagination. POST — create a trip."""

    permission_classes = [IsAuthenticated]
    serializer_class = TripSerializer
    pagination_class = StandardPagination

    def get_queryset(self):
        params = self.request.query_params
        qs = my_trips(self.request)

        city = params.get("city")
        if city:
            qs = qs.filter(city__icontains=city)

        country = params.get("country")
        if country:
            qs = qs.filter(country__code__iexact=country)

        visa_free = filters.get_bool(params, "visa_free")
        if visa_free is not None:
            qs = qs.filter(country__visa_free=visa_free)

        on_date = filters.get_date(params, "date")
        if on_date:
            qs = qs.filter(start_date__lte=on_date, end_date__gte=on_date)

        # a period: trips that overlap it at least partly
        date_from = filters.get_date(params, "date_from")
        date_to = filters.get_date(params, "date_to")
        if date_from and date_to and date_from > date_to:
            raise ValidationError({"date_from": "date_from can't be after date_to."})
        if date_from:
            qs = qs.filter(end_date__gte=date_from)    # not finished before the period starts
        if date_to:
            qs = qs.filter(start_date__lte=date_to)    # starts before the period ends

        search = params.get("search")
        if search:
            qs = qs.filter(Q(title__icontains=search) | Q(city__icontains=search))

        trip_status = filters.get_choice(params, "status", TRIP_STATUSES)
        if trip_status:
            today = timezone.localdate()
            if trip_status == "upcoming":
                qs = qs.filter(start_date__gt=today)
            elif trip_status == "current":
                qs = qs.filter(start_date__lte=today, end_date__gte=today)
            else:  # past
                qs = qs.filter(end_date__lt=today)

        ordering = filters.get_choice(params, "ordering", TRIP_ORDERING)
        if ordering:
            qs = qs.order_by(ordering, "id")

        return qs

    @transaction.atomic
    def perform_create(self, serializer):
        city = serializer.validated_data["city"]
        geo = geocode_or_error(city, "city")
        title = serializer.validated_data.get("title") or city
        trip = serializer.save(title=title, latitude=geo.latitude, longitude=geo.longitude,
                               country=country_from(geo), owner=self.request.user)
        trip.sync_days()


class TripDetail(generics.RetrieveUpdateDestroyAPIView):
    """GET / PUT / PATCH / DELETE /api/trips/{id}/ — one of my trips."""

    permission_classes = [IsAuthenticated]
    serializer_class = TripSerializer

    def get_queryset(self):
        return my_trips(self.request)

    @transaction.atomic
    def perform_update(self, serializer):
        extra = {}
        new_city = serializer.validated_data.get("city")
        if new_city and new_city != serializer.instance.city:
            geo = geocode_or_error(new_city, "city")
            extra = {"latitude": geo.latitude, "longitude": geo.longitude, "country": country_from(geo)}
        trip = serializer.save(**extra)
        trip.sync_days()
        if extra:  # new city: the saved weather belongs to the old city
            trip.days.update(weather_updated_at=None)


@extend_schema(
    summary="Days of a trip with visits and weather",
    responses=inline_serializer(name="TripDaysResponse", fields={
        "trip": TripSerializer(),
        "weather_available": serializers.BooleanField(),
        "days": DaySerializer(many=True),
    }),
)
@api_view(["GET"])
@permission_classes([IsAuthenticated])
def trip_days(request, pk):
    """GET /api/trips/{id}/days/ — days with visits and weather. Stale weather is refreshed here."""
    trip = get_object_or_404(my_trips(request), pk=pk)
    weather_ok = refresh_weather(trip)
    days = trip.days.prefetch_related("visits__place")
    return Response({
        "trip": TripSerializer(trip).data,
        "weather_available": weather_ok,
        "days": DaySerializer(days, many=True).data,
    })


@extend_schema(
    summary="Statistics of a trip",
    responses=inline_serializer(name="TripStats", fields={
        "trip": serializers.IntegerField(),
        "title": serializers.CharField(),
        "days": serializers.IntegerField(),
        "planned_visits": serializers.IntegerField(),
        "unique_places": serializers.IntegerField(),
        "visited": serializers.IntegerField(),
        "visited_percent": serializers.IntegerField(),
        "rainy_days": serializers.IntegerField(),
        "by_category": serializers.DictField(child=serializers.IntegerField()),
        "by_day": inline_serializer(name="TripStatsDay", many=True, fields={
            "date": serializers.DateField(),
            "planned": serializers.IntegerField(),
            "visited": serializers.IntegerField(),
        }),
    }),
)
@api_view(["GET"])
@permission_classes([IsAuthenticated])
def trip_stats(request, pk):
    """GET /api/trips/{id}/stats/ — numbers of a trip, counted by the database (aggregate / annotate)."""
    trip = get_object_or_404(Trip, pk=pk, owner=request.user)
    visits = Visit.objects.filter(day__trip=trip)

    totals = visits.aggregate(
        planned=Count("id"),
        visited=Count("id", filter=Q(visited=True)),
        places=Count("place", distinct=True),
    )
    by_category = {
        row["place__category"]: row["count"]
        for row in visits.values("place__category").annotate(count=Count("id")).order_by("place__category")
    }
    days = trip.days.annotate(
        planned=Count("visits"),
        visited_count=Count("visits", filter=Q(visits__visited=True)),
    ).order_by("date")
    by_day = [{"date": d.date, "planned": d.planned, "visited": d.visited_count} for d in days]
    rainy_days = trip.days.filter(weather_code__gte=51).count()   # same rule as is_rainy()

    planned = totals["planned"]
    return Response({
        "trip": trip.id,
        "title": trip.title,
        "days": len(by_day),
        "planned_visits": planned,
        "unique_places": totals["places"],
        "visited": totals["visited"],
        "visited_percent": round(100 * totals["visited"] / planned) if planned else 0,
        "rainy_days": rainy_days,
        "by_category": by_category,
        "by_day": by_day,
    })


@extend_schema(request=TripCopySerializer, responses={201: TripSerializer})
@api_view(["POST"])
@permission_classes([IsAuthenticated])
def trip_copy(request, pk):
    """POST /api/trips/{id}/copy/ — a new trip with the same city and plan, starting on another date."""
    source = get_object_or_404(Trip.objects.select_related("country"), pk=pk, owner=request.user)
    data_in = TripCopySerializer(data=request.data)
    data_in.is_valid(raise_exception=True)
    data = data_in.validated_data

    start = data["start_date"]
    length = (source.end_date - source.start_date).days
    with transaction.atomic():
        trip = Trip.objects.create(
            title=data.get("title") or f"{source.title} (copy)"[:120],
            city=source.city, country=source.country,
            latitude=source.latitude, longitude=source.longitude,
            start_date=start, end_date=start + timedelta(days=length),
            owner=request.user,
        )
        trip.sync_days()
        # day 1 → day 1, day 2 → day 2 ...: the same places and times, not visited yet
        old_days = source.days.prefetch_related("visits").order_by("date")
        new_days = trip.days.order_by("date")
        Visit.objects.bulk_create([
            Visit(day=new_day, place_id=visit.place_id, time=visit.time)
            for old_day, new_day in zip(old_days, new_days)
            for visit in old_day.visits.all()
        ])
    return Response(TripSerializer(trips_queryset().get(pk=trip.pk)).data, status=status.HTTP_201_CREATED)


@extend_schema(
    summary="Cities of my trips",
    parameters=[OpenApiParameter("country", str, description="Country ISO code, e.g. TR")],
    responses=inline_serializer(name="City", many=True, fields={
        "city": serializers.CharField(),
        "country": serializers.CharField(allow_null=True),
        "country_code": serializers.CharField(allow_null=True),
        "trips_count": serializers.IntegerField(),
    }),
)
@api_view(["GET"])
@permission_classes([IsAuthenticated])
def cities(request):
    """GET /api/cities/ — every city I travel to, with the number of trips (GROUP BY city)."""
    rows = (Trip.objects.filter(owner=request.user)
            .values("city", "country__name", "country__code")
            .annotate(trips_count=Count("id"))
            .order_by("city"))
    country = request.query_params.get("country")
    if country:
        rows = rows.filter(country__code__iexact=country)
    return Response([
        {"city": r["city"], "country": r["country__name"], "country_code": r["country__code"],
         "trips_count": r["trips_count"]}
        for r in rows
    ])


class TripPlaces(generics.ListAPIView):
    """GET /api/trips/{id}/places/ — places planned in this trip (each place once)."""

    permission_classes = [IsAuthenticated]
    serializer_class = PlaceSerializer

    def get_queryset(self):
        trip = get_object_or_404(Trip, pk=self.kwargs["pk"], owner=self.request.user)
        return Place.objects.filter(visits__day__trip=trip).distinct()


class TripsOnDate(generics.ListAPIView):
    """GET /api/dates/{YYYY-MM-DD}/trips/ — my trips that go on this date."""

    permission_classes = [IsAuthenticated]
    serializer_class = TripSerializer

    def get_queryset(self):
        on_date = filters.parse_date(self.kwargs["date"])
        return my_trips(self.request).filter(start_date__lte=on_date, end_date__gte=on_date)


# ---------- Days ----------

def my_days(request):
    return Day.objects.filter(trip__owner=request.user)


class DayDetail(generics.RetrieveUpdateAPIView):
    """GET / PUT / PATCH /api/days/{id}/ — one day, e.g. to set a note: {"note": "museum day"}."""

    permission_classes = [IsAuthenticated]
    serializer_class = DaySerializer

    def get_queryset(self):
        return my_days(self.request).prefetch_related("visits__place")


class DayPlaces(generics.ListAPIView):
    """GET /api/days/{id}/places/ — places of a day (through the many-to-many link)."""

    permission_classes = [IsAuthenticated]
    serializer_class = PlaceSerializer

    def get_queryset(self):
        day = get_object_or_404(my_days(self.request), pk=self.kwargs["pk"])
        return day.places.all()


@extend_schema(request=VisitCreateSerializer, responses={201: VisitSerializer})
class DayVisits(generics.ListCreateAPIView):
    """GET /api/days/{id}/visits/ — the plan of a day. POST — add a place to the day."""

    permission_classes = [IsAuthenticated]
    serializer_class = VisitSerializer

    def get_day(self):
        return get_object_or_404(my_days(self.request).select_related("trip"), pk=self.kwargs["pk"])

    def get_queryset(self):
        return Visit.objects.filter(day=self.get_day()).select_related("place")

    def create(self, request, *args, **kwargs):
        day = self.get_day()
        data_in = VisitCreateSerializer(data=request.data)
        data_in.is_valid(raise_exception=True)
        data = data_in.validated_data

        geo = None
        if "place" not in data and "latitude" not in data:
            # a new place by name: search near the trip's city before opening the transaction
            geo = geocode_or_error(f"{data['name']}, {day.trip.city}", "name")

        with transaction.atomic():
            place = data.get("place") or self.find_or_create_place(data, geo)
            if Visit.objects.filter(day=day, place=place).exists():
                raise ValidationError({"place": "This place is already planned for this day."})
            visit = Visit.objects.create(day=day, place=place, time=data.get("time"),
                                         visited=data.get("visited", False))
        return Response(VisitSerializer(visit).data, status=status.HTTP_201_CREATED)

    @staticmethod
    def find_or_create_place(data, geo):
        category = data.get("category", Place.Category.SIGHT)
        if geo is None:
            # coordinates came from the client: a click on the map or a picked suggestion
            fields = {
                "name": data["name"],
                "address": data.get("address", ""),
                "latitude": data["latitude"],
                "longitude": data["longitude"],
                "category": category,
            }
            if data.get("osm_id"):  # a picked suggestion: the same real place is stored only once
                place, _ = Place.objects.get_or_create(osm_id=data["osm_id"], defaults=fields)
                return place
            return Place.objects.create(**fields)  # a click on the map: always a new place
        defaults = {"name": data["name"], "address": geo.address, "latitude": geo.latitude,
                    "longitude": geo.longitude, "category": category}
        if geo.osm_id:  # the same real place is stored only once
            place, _ = Place.objects.get_or_create(osm_id=geo.osm_id, defaults=defaults)
            return place
        return Place.objects.create(**defaults)


# ---------- Visits ----------

@extend_schema(parameters=[
    OpenApiParameter("trip", int, description="Only visits of this trip"),
    OpenApiParameter("date", str, description="Only visits on this date, YYYY-MM-DD"),
    OpenApiParameter("visited", bool, description="true / false"),
    OpenApiParameter("category", str, enum=Place.Category.values, description="Category of the place"),
    *PAGE_PARAMETERS,
])
class VisitList(generics.ListAPIView):
    """GET /api/visits/?trip=&date=&visited=&category=&page= — all my planned places with filters."""

    permission_classes = [IsAuthenticated]
    serializer_class = VisitSerializer
    pagination_class = StandardPagination

    def get_queryset(self):
        params = self.request.query_params
        qs = (Visit.objects.filter(day__trip__owner=self.request.user)
              .select_related("place", "day").order_by("day__date", "time", "id"))

        trip = filters.get_int(params, "trip")
        if trip is not None:
            qs = qs.filter(day__trip_id=trip)

        on_date = filters.get_date(params, "date")
        if on_date:
            qs = qs.filter(day__date=on_date)

        visited = filters.get_bool(params, "visited")
        if visited is not None:
            qs = qs.filter(visited=visited)

        category = filters.get_choice(params, "category", Place.Category.values)
        if category:
            qs = qs.filter(place__category=category)

        return qs


class VisitDetail(generics.RetrieveUpdateDestroyAPIView):
    """GET / PUT / PATCH / DELETE /api/visits/{id}/ — mark visited, change time, move to another day."""

    permission_classes = [IsAuthenticated]
    serializer_class = VisitSerializer

    def get_queryset(self):
        return Visit.objects.filter(day__trip__owner=self.request.user).select_related("place", "day")


# ---------- Places (shared catalog) ----------

@extend_schema(parameters=[
    OpenApiParameter("category", str, enum=Place.Category.values, description="Category of the place"),
    OpenApiParameter("search", str, description="Name or address contains the text"),
    OpenApiParameter("trip", int, description="Only places planned in this trip of mine (needs login)"),
    OpenApiParameter("planned", bool, description="true: only places planned in at least one trip"),
    OpenApiParameter("ordering", str, enum=PLACE_ORDERING, description="Sort order, - means descending"),
    *PAGE_PARAMETERS,
])
class PlaceList(generics.ListAPIView):
    """GET /api/places/?category=&search=&trip=&ordering=&page= — the shared catalog of places (public)."""

    serializer_class = PlaceSerializer
    pagination_class = StandardPagination

    def get_queryset(self):
        params = self.request.query_params
        ordering = filters.get_choice(params, "ordering", PLACE_ORDERING) or "name"
        qs = Place.objects.order_by(ordering, "id")

        category = filters.get_choice(params, "category", Place.Category.values)
        if category:
            qs = qs.filter(category=category)

        search = params.get("search")
        if search:
            qs = qs.filter(Q(name__icontains=search) | Q(address__icontains=search))

        # places that are planned in at least one trip (a place stays in the catalog after its trip is deleted)
        planned = filters.get_bool(params, "planned")
        if planned is True:
            qs = qs.filter(visits__isnull=False).distinct()
        elif planned is False:
            qs = qs.filter(visits__isnull=True)

        trip = filters.get_int(params, "trip")
        if trip is not None:   # places of one of my trips
            if not self.request.user.is_authenticated:
                raise NotAuthenticated("Log in to see the places of your trips.")
            qs = qs.filter(visits__day__trip_id=trip, visits__day__trip__owner=self.request.user).distinct()

        return qs


@extend_schema(parameters=[
    OpenApiParameter("limit", int, description="How many places, 1–50 (default 10)"),
])
class PopularPlaces(generics.ListAPIView):
    """GET /api/places/popular/ — places planned in the most trips of all travellers (public, only numbers)."""

    serializer_class = PopularPlaceSerializer

    def get_queryset(self):
        limit = filters.get_int(self.request.query_params, "limit") or 10
        if not 1 <= limit <= 50:
            raise ValidationError({"limit": "Use a number from 1 to 50."})
        return (Place.objects
                .annotate(trips_count=Count("visits__day__trip", distinct=True), visits_count=Count("visits"))
                .filter(trips_count__gt=0)
                .order_by("-trips_count", "-visits_count", "name")[:limit])


class PlaceDetail(generics.RetrieveUpdateDestroyAPIView):
    """GET / PUT / PATCH / DELETE /api/places/{id}/. A place that is planned in some day can't be deleted (409)."""

    queryset = Place.objects.all()
    serializer_class = PlaceSerializer

    def perform_destroy(self, instance):
        try:
            instance.delete()
        except ProtectedError:
            raise Conflict(f"The place is planned in {instance.visits.count()} visit(s). Remove the visits first.")


class PlaceTrips(generics.ListAPIView):
    """GET /api/places/{id}/trips/ — my trips that visit this place."""

    permission_classes = [IsAuthenticated]
    serializer_class = TripSerializer

    def get_queryset(self):
        place = get_object_or_404(Place, pk=self.kwargs["pk"])
        return my_trips(self.request).filter(id__in=Trip.objects.filter(days__visits__place=place))


class PlaceDays(generics.ListAPIView):
    """GET /api/places/{id}/days/ — days (of any of my trips) when this place is planned."""

    permission_classes = [IsAuthenticated]
    serializer_class = DayShortSerializer

    def get_queryset(self):
        place = get_object_or_404(Place, pk=self.kwargs["pk"])
        return place.days.filter(trip__owner=self.request.user).select_related("trip").order_by("date", "id")


# ---------- Countries ----------

def countries_queryset(user):
    """Countries are public; trips_count counts only the trips of the logged-in user (0 for guests)."""
    if user.is_authenticated:
        trips_count = Count("trips", filter=Q(trips__owner=user))
    else:
        trips_count = Value(0, output_field=IntegerField())
    return Country.objects.annotate(trips_count=trips_count).order_by("name")


@extend_schema(parameters=[
    OpenApiParameter("visa_free", bool, description="Only visa-free (true) or visa (false) countries"),
    OpenApiParameter("search", str, description="Name or ISO code contains the text"),
    OpenApiParameter("ordering", str, enum=COUNTRY_ORDERING, description="Sort order, - means descending"),
    *PAGE_PARAMETERS,
])
class CountryList(generics.ListAPIView):
    """GET /api/countries/?visa_free=&search=&ordering=&page= — countries (public)."""

    serializer_class = CountrySerializer
    pagination_class = StandardPagination

    def get_queryset(self):
        params = self.request.query_params
        qs = countries_queryset(self.request.user)

        visa_free = filters.get_bool(params, "visa_free")
        if visa_free is not None:
            qs = qs.filter(visa_free=visa_free)

        search = params.get("search")
        if search:
            qs = qs.filter(Q(name__icontains=search) | Q(code__iexact=search))

        ordering = filters.get_choice(params, "ordering", COUNTRY_ORDERING)
        if ordering:
            qs = qs.order_by(ordering, "id")
        return qs


class CountryDetail(generics.RetrieveUpdateAPIView):
    """GET / PATCH /api/countries/{id}/ — e.g. mark a country visa-free: {"visa_free": true, "visa_free_days": 30}."""

    serializer_class = CountrySerializer
    http_method_names = ["get", "patch", "head", "options"]

    def get_queryset(self):
        return countries_queryset(self.request.user)


class CountryPlaces(generics.ListAPIView):
    """GET /api/countries/{id}/places/ — places planned in my trips to this country."""

    permission_classes = [IsAuthenticated]
    serializer_class = PlaceSerializer

    def get_queryset(self):
        country = get_object_or_404(Country, pk=self.kwargs["pk"])
        return Place.objects.filter(visits__day__trip__country=country,
                                    visits__day__trip__owner=self.request.user).distinct()


class CountryTrips(generics.ListAPIView):
    """GET /api/countries/{id}/trips/ — my trips to this country."""

    permission_classes = [IsAuthenticated]
    serializer_class = TripSerializer

    def get_queryset(self):
        country = get_object_or_404(Country, pk=self.kwargs["pk"])
        return my_trips(self.request).filter(country=country)


# ---------- Service ----------

@extend_schema(
    summary="Backend and database status",
    responses={200: inline_serializer(name="HealthResponse", fields={
        "status": serializers.CharField(), "db": serializers.CharField()})},
)
@api_view(["GET"])
def health(request):
    """GET /api/health/ — is the backend up and can it reach the database?"""
    try:
        with connection.cursor() as cursor:
            cursor.execute("SELECT 1")
    except DatabaseError:
        return Response({"status": "error", "db": "unreachable"}, status=status.HTTP_503_SERVICE_UNAVAILABLE)
    return Response({"status": "ok", "db": "connected"})


@extend_schema(
    summary="Place suggestions while typing",
    parameters=[
        OpenApiParameter("q", str, required=True, description="What the user is typing, at least 3 characters"),
        OpenApiParameter("trip", int, description="Places near this trip's city come first; other countries are hidden"),
    ],
    responses={200: inline_serializer(name="PlaceSuggestion", many=True, fields={
        "name": serializers.CharField(),
        "address": serializers.CharField(),
        "latitude": serializers.FloatField(),
        "longitude": serializers.FloatField(),
        "country": serializers.CharField(),
        "country_code": serializers.CharField(),
        "osm_id": serializers.CharField(),
    })},
)
@api_view(["GET"])
@permission_classes([IsAuthenticated])
def place_suggestions(request):
    """GET /api/places/suggest/?q=starb&trip=5 — up to 6 places for the dropdown. Nothing is saved."""
    query = request.query_params.get("q", "").strip()
    if len(query) < 3:
        return Response([])            # too short to search: no request to the external service

    trip = None
    trip_id = filters.get_int(request.query_params, "trip")
    if trip_id:
        trip = get_object_or_404(my_trips(request), pk=trip_id)

    try:
        results = suggest_places(query, trip.latitude if trip else None, trip.longitude if trip else None)
    except ExternalServiceError:
        raise ServiceUnavailable("Place search is unavailable. Try again later.")

    if trip and trip.country:          # a café in another country is never what the user wants
        results = [r for r in results if not r.country_code or r.country_code == trip.country.code]
    return Response([asdict(r) for r in results[:6]])


@extend_schema(
    summary="Preview a place search before adding it",
    parameters=[OpenApiParameter("q", str, required=True, description='What to search, e.g. "Galata Tower, Istanbul"')],
    responses={200: inline_serializer(name="GeocodeResponse", fields={
        "latitude": serializers.FloatField(), "longitude": serializers.FloatField(),
        "name": serializers.CharField(), "address": serializers.CharField(),
        "country": serializers.CharField(), "country_code": serializers.CharField(),
        "osm_id": serializers.CharField()})},
)
@api_view(["GET"])
@permission_classes([IsAuthenticated])
def geocode_search(request):
    """GET /api/geocode/?q=... — find coordinates without saving anything."""
    query = request.query_params.get("q", "").strip()
    if len(query) < 2:
        raise ValidationError({"q": "Send at least 2 characters, e.g. ?q=Galata Tower, Istanbul"})
    return Response(asdict(geocode_or_error(query, "q")))