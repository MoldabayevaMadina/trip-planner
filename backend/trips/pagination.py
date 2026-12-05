"""
Pagination with query parameters: ?page=2&page_size=20

Response:
{"count": 40, "total_pages": 4, "page": 2, "page_size": 10,
 "next": "http://.../api/places/?page=3", "previous": "http://.../api/places/?page=1",
 "results": [...]}

- page_size: 10 by default, at most 50 (a bigger value is cut to 50).
- A page that does not exist (?page=99) -> 404 {"detail": "Invalid page."}
"""
from rest_framework.pagination import PageNumberPagination
from rest_framework.response import Response


class StandardPagination(PageNumberPagination):
    page_size = 10
    page_size_query_param = "page_size"
    max_page_size = 50

    def get_paginated_response(self, data):
        return Response({
            "count": self.page.paginator.count,            # all objects that match the filters
            "total_pages": self.page.paginator.num_pages,
            "page": self.page.number,
            "page_size": self.get_page_size(self.request),
            "next": self.get_next_link(),
            "previous": self.get_previous_link(),
            "results": data,
        })

    def get_paginated_response_schema(self, schema):
        """The same format for the API docs (Swagger)."""
        result = super().get_paginated_response_schema(schema)
        result["properties"]["total_pages"] = {"type": "integer", "example": 4}
        result["properties"]["page"] = {"type": "integer", "example": 2}
        result["properties"]["page_size"] = {"type": "integer", "example": 10}
        return result